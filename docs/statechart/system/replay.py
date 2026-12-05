"""Replay the System statechart bugs against the real job_hunter code.

Run from the job_hunter folder:  python docs/statechart/system/replay.py
Each bug is driven through the entry points the UI and the pipeline use:
POST /api/status/bulk (the Register page and Undo), jev_scorer.import_fit_csvs (the run's
scoring step) and POST /api/import/fit-csv (the Scoring page upload). It asserts only the row
status that GET /api/jobs returns. The ghost-run replay drives GET /api/runs and /api/runs/live, the
two polls of the Runs page, and asserts the state they return. It uses a temporary database and touches
no other file.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import jev_scorer as js  # noqa: E402
import orchestrator  # noqa: E402
from job_db import JobDB  # noqa: E402

JOB = {"source": "seek", "link": "https://www.seek.com.au/job/81234567", "title": "Process Analyst",
       "company": "Co", "description": "duties " * 60}


def answers(fit: int) -> dict:
    """JEV answers shaped like typesafe_sdk's: fit=3 accepts (score > 0), fit=0 sets a disqualifier (score 0)."""
    a = {f"anzsco_{k}": {"type": "noul", "noul": 0.9} for k in js.ANZSCO_CORE}
    a.update({f"anzsco_{k}": {"type": "noul", "noul": 0.1} for k in js.ANZSCO_CONTEXT})
    a.update({k: {"type": "noul", "noul": 0.05 if fit else 0.9} for k in js.DISQUALIFIERS})
    a["family"] = {"type": "choice", "choice": "methods_process_improvement"}
    a["fs"] = {"type": "noul", "noul": 0.1}
    a["fit"] = {"type": "score", "score": float(fit)}
    return a


def setup(tmp: Path):
    db_path = tmp / "jobs.sqlite"
    with JobDB(db_path) as db:
        db.ingest(JOB)
        row = db.query_jobs()[0]
    os.environ["JOB_DB_PATH"] = str(db_path)
    api.resolve_db_path = lambda *a: db_path
    js.ROOT = tmp
    return TestClient(api.app), {"base_url": row["base_url"], "ref_id": row["ref_id"]}


def status(client, key) -> str:
    rows = client.get("/api/jobs", params={"q": key["ref_id"]}).json()
    items = rows["items"] if isinstance(rows, dict) else rows
    return next(r["status"] for r in items if r["ref_id"] == key["ref_id"])


def scorer_csv(tmp: Path, key, fit: int) -> Path:
    row = js.to_row({**JOB, "ref_id": key["ref_id"]}, {"answers": answers(fit), "model": "jev-replay", "input_tokens": 1})
    path = tmp / f"pack_fit_anzsco_{fit}.csv"
    js.write_csv(path, [row])
    return path


def bug1() -> tuple[bool, str]:
    """Bug 1: you mark a packed row Passed during scoring; the scorer import overwrites the lock."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        client, key = setup(tmp)
        csv_path = scorer_csv(tmp, key, fit=3)
        r = client.post("/api/status/bulk", json={"items": [key], "status": "Passed", "unlock": "none"}).json()
        assert r["updated"], r
        before = status(client, key)
        js.import_fit_csvs([csv_path])
        after = status(client, key)
        return before == "Passed" and after != "Passed", f"{before} -> {after}"


def bug1_upload() -> tuple[bool, str]:
    """Bug 1 through the Scoring page: uploading the same CSV with unlock_live off moves a Passed row."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        client, key = setup(tmp)
        csv_path = scorer_csv(tmp, key, fit=3)
        client.post("/api/status/bulk", json={"items": [key], "status": "Passed", "unlock": "none"})
        before = status(client, key)
        with csv_path.open("rb") as fh:
            client.post("/api/import/fit-csv", files={"files": (csv_path.name, fh, "text/csv")},
                        data={"unlock_live": "false", "dry_run": "false"})
        after = status(client, key)
        return before == "Passed" and after != "Passed", f"{before} -> {after}"


def bug2() -> tuple[bool, str]:
    """Bug 2: you mark a packed row Skip; the scorer import sets Passed; your Undo overwrites that lock."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        client, key = setup(tmp)
        csv_path = scorer_csv(tmp, key, fit=0)
        client.post("/api/status/bulk", json={"items": [key], "status": "Skip", "unlock": "none"})
        js.import_fit_csvs([csv_path])
        locked = status(client, key)
        client.post("/api/status/bulk", json={"items": [key], "status": "New", "unlock": "all"})
        after = status(client, key)
        return locked == "Passed" and after == "New", f"Skip -> {locked} (scorer) -> {after} (Undo)"


def ghost_run() -> tuple[bool, str]:
    """NoGhostRun: the run's process stops during scoring; the Runs page polls and still sees it live."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        client, _ = setup(tmp)
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        store = orchestrator.RunStore(os.environ["JOB_DB_PATH"])
        run = orchestrator.Run(run_id="20261025_000000_ghst", options={"categories": [], "statuses": ["New"]})
        run.state, run.pid = "scoring", gone.pid
        store.save(run)
        store.close()
        live = client.get("/api/runs/live").json()
        row = next(r for r in client.get("/api/runs").json() if r["run_id"] == run.run_id)
        return row["state"] == "scoring", f"live poll -> {live and live['state']}, run list -> {row['state']}"


if __name__ == "__main__":
    bad = 0
    for name, fn in (("bug 3 (scorer import)", bug1), ("bug 3 (Scoring page upload)", bug1_upload), ("bug 4 (Undo)", bug2),
                     ("ghost run (process gone)", ghost_run)):
        hit, detail = fn()
        print(f"{name}: {'reproduced' if hit else 'not reproduced'} ({detail})")
        bad += hit
    sys.exit(1 if bad else 0)
