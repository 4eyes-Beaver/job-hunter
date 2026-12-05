#!/usr/bin/env python3
"""Replay each bug story from docs/statechart/stories.md against the real code.

Run from the repository root:  python docs/statechart/replay_bugs.py
Needs: fastapi httpx pandas streamlit python-dotenv typesafe-sdk (the app's own imports).

The script copies the repository into a temporary folder, so it never touches a real jobs.sqlite.
One step of each story is one call below. Two steps cannot run live, and the script fakes them:
  - "14 days pass" moves metadata.applied_at back 15 days in the database.
  - "the scorer imports" calls import_fit_csvs, the function the scorer calls after the LLM
    scores a pack (jev_scorer.py:562). The JEV step needs a TypeSafe API key.
"""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORK = Path(tempfile.mkdtemp(prefix="job_hunter_replay_"))
shutil.copytree(REPO, WORK / "repo", ignore=shutil.ignore_patterns(".git", "node_modules", ".ak", ".env"))
ROOT = WORK / "repo"
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import app as streamlit_app  # noqa: E402
import jev_scorer as scorer  # noqa: E402
from job_db import JobDB  # noqa: E402

DB = ROOT / "database" / "jobs.sqlite"
JOB = {
    "source": "LinkedIn",
    "title": "Business Improvement Manager",
    "company": "Example Bank",
    "location": "Sydney NSW",
    "link": "https://au.linkedin.com/jobs/view/business-improvement-manager-4400000001",
    "description": "Lead process improvement across operations.",
}
REF = "4400000001"
BASE = "https://au.linkedin.com/jobs/view/business-improvement-manager-4400000001"
client = TestClient(api.app)


def fresh_register() -> None:
    for p in DB.parent.glob("jobs.sqlite*"):
        p.unlink()
    shutil.rmtree(ROOT / "exports", ignore_errors=True)


def scrape_finds_listing() -> None:
    with JobDB(DB) as db:
        db.register(JOB, status="New")


def status_now() -> str:
    rows = client.get("/api/jobs").json()
    return next(r["status"] for r in rows if r["ref_id"] == REF)


def click(status: str) -> None:
    r = client.post("/api/status", json={"base_url": BASE, "ref_id": REF, "status": status})
    assert r.status_code == 200, f"click {status}: {r.status_code} {r.text}"


def unlock_and_set(status: str) -> None:
    r = client.post("/api/status", json={"base_url": BASE, "ref_id": REF, "status": status, "force": True})
    assert r.status_code == 200, f"unlock {status}: {r.status_code} {r.text}"


def open_analytics() -> None:
    assert client.get("/api/analytics").status_code == 200


def fourteen_days_pass() -> None:
    conn = sqlite3.connect(DB)
    meta = json.loads(conn.execute("SELECT metadata_json FROM jobs WHERE ref_id=?", (REF,)).fetchone()[0])
    meta["applied_at"] = (datetime.now(timezone.utc) - timedelta(days=15)).replace(microsecond=0).isoformat()
    conn.execute("UPDATE jobs SET metadata_json=? WHERE ref_id=?", (json.dumps(meta), REF))
    conn.commit()
    conn.close()


def pipeline(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run([sys.executable, "pipeline.py", "--db", str(DB), *args], cwd=ROOT, capture_output=True, text=True)
    assert not check or r.returncode == 0, f"pipeline {args}: {r.stdout}{r.stderr}"
    return r


def click_auto_score() -> None:
    pipeline("auto-score", check=False)
    packs = list((ROOT / "exports" / "packs").glob("run_*_s*_n*.json"))
    assert packs, "auto-score wrote no pack"
    assert any(j["ref_id"] == REF for j in json.loads(packs[0].read_text())), "job not in the pack"


def score_csv(score: int) -> Path:
    path = WORK / f"scores_{score}.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ref_id", "title", "company", "FIT_SCORE", "ANZSCO_224712_SCORE"])
        w.writerow([REF, JOB["title"], JOB["company"], 80, score])
    return path


def scorer_imports(score: int) -> None:
    scorer.import_fit_csvs([score_csv(score)], unlock_live=scorer.UNLOCK_LIVE)


class Upload:
    def __init__(self, path: Path):
        self.name = path.name
        self._data = path.read_bytes()

    def getvalue(self) -> bytes:
        return self._data


def drop_old_score_csv(score: int) -> None:
    streamlit_app._apply_fit_csvs([Upload(score_csv(score))], unlock_live=False)


def import_chat_with_apply_status(decision: str) -> None:
    path = WORK / "scores.json"
    path.write_text(json.dumps([{"ref_id": REF, "source": "LinkedIn", "score": 8, "decision": decision}]))
    pipeline("import", str(path), "--apply-status")


def run_reset_scores() -> None:
    pipeline("reset-scores")


def story(n: int, rule: str, steps, expect: str) -> bool:
    fresh_register()
    for name, call in steps:
        call()
        print(f"   {name:48} -> {status_now()}")
    got = status_now()
    ok = got == expect
    print(f"bug {n} ({rule}): ends in {got!r}; story says {expect!r}: {'REPRODUCED' if ok else 'NOT reproduced'}\n")
    return ok


SCRAPE = ("the scrape finds the listing", scrape_finds_listing)
AUTO = ("you click Auto-score", click_auto_score)
APPLIED_TO_NO_REPLY = [
    SCRAPE,
    ("you click Applied", lambda: click("Applied")),
    ("14 days pass", fourteen_days_pass),
    ("you open Analytics", open_analytics),
]

results = [
    story(1, "DecisionKept", [
        SCRAPE, AUTO,
        ("you click Passed", lambda: click("Passed")),
        ("the scorer imports score 0", lambda: scorer_imports(0)),
    ], "Skip"),
    story(2, "ReviewKept", [
        SCRAPE, AUTO,
        ("you click Pending Review", lambda: click("Pending Review")),
        ("the scorer imports score 0", lambda: scorer_imports(0)),
    ], "Skip"),
    story(3, "DecisionKept", APPLIED_TO_NO_REPLY + [
        ("you import Chat scores with apply-status (Apply)", lambda: import_chat_with_apply_status("Apply")),
    ], "Apply"),
    story(4, "DecisionKept", APPLIED_TO_NO_REPLY + [
        ("you run reset-scores", run_reset_scores),
    ], "New"),
    story(5, "NoReplyOnlyAfterWait", [
        SCRAPE,
        ("you click Rejected", lambda: click("Rejected")),
        ("14 days pass", fourteen_days_pass),
        ("you unlock and set Applied", lambda: unlock_and_set("Applied")),
        ("you open Analytics", open_analytics),
    ], "No Reply after applied"),
    story(6, "DecisionKept", [
        SCRAPE, AUTO,
        ("you click Applied", lambda: click("Applied")),
        ("the scorer imports score 0", lambda: scorer_imports(0)),
        ("14 days pass", fourteen_days_pass),
        ("you open Analytics", open_analytics),
        ("you drop the old score CSV (score 0)", lambda: drop_old_score_csv(0)),
    ], "Skip"),
]
shutil.rmtree(WORK, ignore_errors=True)
print(f"{sum(results)} of {len(results)} stories reproduced")
sys.exit(0 if all(results) else 1)
