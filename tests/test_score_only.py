"""Score only: pack the chosen statuses (New only, say) through the same orchestrator, without scraping."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import types
from pathlib import Path

try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

import pytest
from fastapi.testclient import TestClient

import api
from job_db import JobDB
import orchestrator
from tests.test_run_all import archived, last_run, repo, run, statuses, waiting  # noqa: F401 - repo is a fixture

SEED = {"5001": "New", "5002": "New", "5003": "New", "5004": "Apply", "5005": "Watch", "5006": "Passed"}

SEED_SCRIPT = r'''
import json, sqlite3, sys
from job_db import JobDB
seed = json.loads(sys.argv[1])
db = JobDB("database/jobs.sqlite")
for ref in seed:
    db.register({"source": "seek", "link": f"https://www.seek.com.au/job/{ref}", "title": f"role {ref}",
                 "company": f"Co {ref}", "description": f"duties {ref} " * 30, "keyword": "seed", "lane": "seed"})
db.close()
conn = sqlite3.connect("database/jobs.sqlite")
for ref, status in seed.items():
    conn.execute("UPDATE jobs SET status = ? WHERE ref_id = ?", (status, ref))
conn.commit()
'''


def seed(repo: Path) -> None:
    proc = subprocess.run([sys.executable, "-c", SEED_SCRIPT, json.dumps(SEED)], cwd=repo, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert statuses(repo) == SEED


def packed_refs(repo: Path, names: list[str]) -> set[str]:
    refs = set()
    for name in names:
        path = next(p for d in ("exports/packs", "exports/packs/OLD") for p in (repo / d).glob(f"{Path(name).stem}*.json"))
        refs |= {str(j["ref_id"]) for j in json.loads(path.read_text())}
    return refs


@pytest.mark.parametrize("raw, want", [(None, ["New", "Apply", "Watch"]), ("", ["New", "Apply", "Watch"]),
                                       ("New", ["New"]), (" watch , new ", ["New", "Watch"]), (["Apply"], ["Apply"])])
def test_statuses_parse_to_the_scorable_ones_in_order(raw, want):
    assert orchestrator.parse_statuses(raw) == want


@pytest.mark.parametrize("raw, words", [("Passed", "locked"), ("Pending Review", "locked"), ("Applied", "locked"),
                                        ("Skip", "not scored"), ("Bogus", "Unknown status")])
def test_locked_unscored_and_unknown_statuses_are_refused(raw, words):
    with pytest.raises(ValueError, match=words):
        orchestrator.parse_statuses(raw)


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setenv("JOB_DB_PATH", str(path))
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    monkeypatch.setattr(orchestrator, "PACK_DIR", tmp_path / "packs")
    (tmp_path / "packs").mkdir()
    db = JobDB(path)
    for ref in SEED:
        db.register({"source": "seek", "link": f"https://www.seek.com.au/job/{ref}", "title": f"role {ref}",
                     "company": f"Co {ref}", "description": "d " * 150, "keyword": "seed", "lane": "seed"})
    db.close()
    with sqlite3.connect(path) as conn:
        conn.executemany("UPDATE jobs SET status = ? WHERE ref_id = ?", [(s, r) for r, s in SEED.items()])
    launched: list[list[str]] = []
    monkeypatch.setattr(api, "_launch", lambda args: launched.append(args) or api.RunStarted(run_id="r1", log="logs/x"))
    c = TestClient(api.app)
    c.launched = launched
    return c


def test_the_api_passes_chosen_statuses_and_refuses_locked_ones(client):
    assert client.post("/api/runs", json={"mode": "auto-score", "statuses": ["New"], "max_jobs": 3}).status_code == 202
    args = client.launched[-1]
    assert args[0] == "auto-score"
    assert args[args.index("--statuses") + 1] == "New" and args[args.index("--max-jobs") + 1] == "3"

    assert client.post("/api/runs", json={"mode": "auto-score"}).status_code == 202
    assert "--statuses" not in client.launched[-1], "no statuses keeps the default New/Apply/Watch"

    for bad in (["Passed"], ["New", "Applied"], ["Skip"], ["nope"], []):
        r = client.post("/api/runs", json={"mode": "auto-score", "statuses": bad})
        assert r.status_code == 422, bad
    assert len(client.launched) == 2, "a refused request starts nothing"


def test_the_pack_preview_counts_what_a_run_would_pack(client):
    p = client.get("/api/runs/pack-preview", params={"statuses": "New"}).json()
    assert (p["statuses"], p["to_pack"], p["with_status"], p["in_waiting_packs"]) == (["New"], 3, 3, 0)
    assert p["scorable"] == ["New", "Apply", "Watch"] and "Passed" in p["locked"]
    assert client.get("/api/runs/pack-preview", params={"statuses": "New", "max_jobs": 2}).json()["to_pack"] == 2
    assert client.get("/api/runs/pack-preview").json()["to_pack"] == 5, "default New/Apply/Watch"

    (orchestrator.PACK_DIR / "run_x_s1_n1.json").write_text(json.dumps([{"ref_id": "5001"}]))
    p = client.get("/api/runs/pack-preview", params=[("statuses", "New")]).json()
    assert (p["to_pack"], p["in_waiting_packs"]) == (2, 1), "a row in a waiting pack is not packed again"
    assert client.get("/api/runs/pack-preview", params={"statuses": "Passed"}).status_code == 422


def test_score_only_new_packs_only_new_rows_without_scraping(repo: Path):
    seed(repo)
    proc = run(repo, "auto-score", "--statuses", "New")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r = last_run(repo)
    assert r["state"] == "done"
    assert json.loads(r["options_json"])["statuses"] == ["New"] and json.loads(r["options_json"])["categories"] == []
    assert not (repo / "scrape_calls.txt").exists(), "score only never scrapes"
    assert f"[run {r['run_id']}] scraping" not in proc.stdout and f"[run {r['run_id']}] exporting" in proc.stdout, \
        "the run never enters the scraping state"
    assert packed_refs(repo, r["detail"]["packs"]) == {"5001", "5002", "5003"}
    assert (r["detail"]["packed_jobs"], r["detail"]["eligible_jobs"]) == (3, 3)
    assert waiting(repo) == [] and len(archived(repo)) == 1, "the pack moves to OLD once fully scored"
    got = statuses(repo)
    assert {got[k] for k in ("5001", "5002", "5003")} <= {"Skip", "Pending Review"}
    assert (got["5004"], got["5005"], got["5006"]) == ("Apply", "Watch", "Passed"), "other statuses untouched"
    with sqlite3.connect(repo / "database" / "jobs.sqlite") as conn:
        calls = conn.execute("SELECT call_kind, COUNT(*) FROM jev_calls WHERE run_id = ? AND call_kind != 'canary' "
                             "GROUP BY 1 ORDER BY 1", (r["run_id"],)).fetchall()
        scope = conn.execute("""SELECT detail, observed FROM run_checks WHERE run_id = ? AND "check" = 'pack_scope'""",
                             (r["run_id"],)).fetchone()
    assert calls == [("ad", 3), ("fit", 3)], "every JEV call is stored with the run"
    assert scope[1] == "New" and "score only, no scrape" in scope[0]


def test_max_jobs_caps_a_score_only_run(repo: Path):
    seed(repo)
    proc = run(repo, "auto-score", "--statuses", "New", "--max-jobs", "2")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r = last_run(repo)
    assert (r["detail"]["packed_jobs"], r["detail"]["eligible_jobs"]) == (2, 3)
    assert list(statuses(repo).values()).count("New") == 1


def test_a_failed_score_only_pack_stays_waiting_and_resume_keeps_the_statuses(repo: Path):
    seed(repo)
    assert run(repo, "auto-score", "--statuses", "New", FAKE_LLM_DOWN="1").returncode == 1
    r = last_run(repo)
    assert (r["state"], r["detail"]["failed_step"]) == ("failed", "scoring")
    assert len(waiting(repo)) == 1 and archived(repo) == [], "not fully scored: the pack stays in packs/"
    proc = run(repo, "auto-score", "--resume", r["run_id"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r2 = last_run(repo)
    assert (r2["run_id"], r2["state"]) == (r["run_id"], "done")
    assert json.loads(r2["options_json"])["statuses"] == ["New"]
    assert waiting(repo) == [] and len(archived(repo)) == 1
    assert statuses(repo)["5004"] == "Apply"


def test_the_cli_refuses_a_locked_status(repo: Path):
    proc = run(repo, "auto-score", "--statuses", "Passed")
    assert proc.returncode != 0 and "locked" in proc.stderr
