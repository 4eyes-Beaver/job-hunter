"""One database per run, the durable run log, lost-score checks, and recover-scores."""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api
import orchestrator
import run_health
import run_log
from tests.test_run_all import repo, run, run_id_of  # noqa: F401 - repo is a fixture

SECRET = "sk-" + "test-fake-key-for-redaction-0123456789"


def q(db: Path, sql: str, *args):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, args).fetchall()
    finally:
        conn.close()


def run_outside(repo: Path, **env) -> tuple[Path, str]:
    """run-all with the database outside the repo, as on the user's PC (JOB_DB_PATH=..\\local_only\\...)."""
    db = repo.parent / f"{repo.name}_local_only" / "jobs.sqlite"
    db.parent.mkdir(exist_ok=True)
    (repo / "health_thresholds.json").write_text(json.dumps({"accept_rate_warn": 0.9, "accept_rate_fail": 0.9}))
    proc = run(repo, "--db", str(db), "run-all", **env)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return db, run_id_of(proc)


def test_every_card_scrapes_into_the_run_database_not_a_stray_repo_file(repo: Path):
    stray = repo / "database" / "jobs.sqlite"
    db, run_id = run_outside(repo)
    assert not stray.exists() or q(stray, "SELECT COUNT(*) FROM sqlite_master WHERE name='jobs'") == [(0,)] \
        or q(stray, "SELECT COUNT(*) FROM jobs") == [(0,)], "nothing is written to the repo database"
    assert q(db, "SELECT COUNT(*) FROM jobs") == [(7,)]
    assert q(db, "SELECT COUNT(*) FROM jobs WHERE json_extract(metadata_json, '$.jev_decision') != ''") == [(7,)], \
        "the jobs the cards found are the jobs that get scored"
    checks = {c: s for c, s in q(db, 'SELECT "check", severity FROM run_checks WHERE run_id = ?', run_id)}
    assert checks["one_database"] == "ok" and checks["scores_in_register"] == "ok"
    detail = json.loads(q(db, "SELECT detail_json FROM pipeline_runs WHERE run_id = ?", run_id)[0][0])
    banks = detail["streams"]["Bank-only"]
    assert (banks["found"], banks["database"]) == (3, str(db)) and banks["new_jobs"] in (2, 3)
    assert sum(s["new_jobs"] for s in detail["streams"].values()) == 7, "new_jobs counts inserts, not finds"
    assert sum(s["duplicates"] for s in detail["streams"].values()) == 2, "the shared job is a duplicate twice"


def test_a_finished_run_has_its_events_and_a_redacted_log_file(repo: Path):
    db, run_id = run_outside(repo, FAKE_SCRAPE_LEAK="1", TYPESAFE_API_KEY=SECRET)
    events = q(db, "SELECT step, level, message, counts_json FROM run_events WHERE run_id = ? ORDER BY id", run_id)
    steps = [e[0] for e in events]
    for step in ("start", "scrape", "pack", "score", "import", "status", "end", "health"):
        assert step in steps, step
    pack = json.loads(next(e[3] for e in events if e[0] == "pack" and "packed" in e[2]))
    assert pack["packed"] == 7 and pack["by_status"] == {"New": 7} and pack["first_seen_this_run"] == 7
    status = json.loads(next(e[3] for e in events if e[0] == "status" and "before and after" in e[2]))
    assert status["before"] == {} and sum(status["after"].values()) == 7
    queries = [json.loads(e[3]) for e in events if e[0] == "scrape" and " / " in e[2]]
    assert {x["card"] for x in queries} == {"Bank-only", "ANZSCO 224712", "AI Enablement"}
    cards = [json.loads(e[3]) for e in events if e[0] == "scrape" and "attempt" in e[2]]
    assert cards and all(c["started_at"].endswith("+00:00") for c in cards)
    scores = [json.loads(e[3]) for e in events if e[0] == "score" and "scored" in e[2]]
    assert scores and all(s["done_at"] and s["done_at"].endswith("+00:00") for s in scores)

    log = db.parent / "run_logs" / f"run_{run_id}.log"
    text = log.read_text(encoding="utf-8")
    assert "----- scrape: Bank-only attempt 1" in text and "----- score: JEV scorer" in text, "child logs are in the run log"
    assert SECRET not in text and "<hidden>" in text
    assert SECRET not in json.dumps(events)
    detail = json.loads(q(db, "SELECT detail_json FROM pipeline_runs WHERE run_id = ?", run_id)[0][0])
    assert detail["run_log"] == str(log) and sum(detail["status_after"].values()) == 7


def test_redact_hides_key_values_and_key_assignments(monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", SECRET)
    assert run_log.redact(f"got {SECRET}") == "got <hidden>"
    assert run_log.redact("JEV_TOKEN=abc123") == "JEV_TOKEN=<hidden>"
    assert run_log.redact("JOB_DB_PATH=E:/x/jobs.sqlite") == "JOB_DB_PATH=E:/x/jobs.sqlite"


def test_one_database_fails_when_a_card_or_an_import_used_another_file(tmp_path: Path):
    db = tmp_path / "a.sqlite"
    ok = run_health.one_database(db, {"banks": f"Database: {db}\n"}, {"p1": {"imported_db": str(db)}})
    assert ok.severity == "ok"
    bad = run_health.one_database(db, {"banks": f"Database: {tmp_path / 'b.sqlite'}\n"}, {"p1": {"imported_db": str(db)}})
    assert bad.severity == "fail" and "banks scraped into" in bad.detail


def _lose_the_database(db: Path, keep_as: Path) -> None:
    """What happened on 25 Oct: the scored database was renamed and an unscored copy took its place."""
    shutil.copy(db, keep_as)
    conn = sqlite3.connect(db)
    with conn:
        for t in ("pipeline_runs", "jev_calls", "run_checks", "job_flags", "run_events"):
            conn.execute(f"DELETE FROM {t}")
        conn.execute("UPDATE jobs SET status = 'New', metadata_json = '{}'")
    conn.close()


def _digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_lost_scores_fail_the_integrity_check_and_recover_scores_puts_them_back(repo: Path):
    db, run_id = run_outside(repo)
    old = db.with_name("jobs.sqlite_COPY_before new redesign")
    want = dict(q(db, "SELECT ref_id, status FROM jobs"))
    _lose_the_database(db, old)

    checks = {c.check: c for c in run_health.integrity(db, root=repo)}
    assert checks["run_history_missing"].severity == "fail" and run_id in checks["run_history_missing"].detail

    before = _digest(db)
    dry = run(repo, "--db", str(db), "recover-scores", "--run", run_id, "--from-db", str(old))
    assert dry.returncode == 0, dry.stdout + dry.stderr
    assert "DRY RUN" in dry.stdout and "Jobs holding this run's scores: 7" in dry.stdout
    assert _digest(db) == before and not list(db.parent.glob("*.bak_before_recover_*")), "a dry run writes nothing"

    real = run(repo, "--db", str(db), "recover-scores", "--run", run_id, "--from-db", str(old), "--apply")
    assert real.returncode == 0, real.stdout + real.stderr
    assert len(list(db.parent.glob("jobs.sqlite.bak_before_recover_*"))) == 1
    assert dict(q(db, "SELECT ref_id, status FROM jobs")) == want
    assert q(db, "SELECT COUNT(*) FROM pipeline_runs WHERE run_id = ?", run_id) == [(1,)]
    assert q(db, "SELECT COUNT(*) FROM jev_calls") == q(old, "SELECT COUNT(*) FROM jev_calls")
    assert {c.check: c.severity for c in run_health.integrity(db, root=repo)}["scores_in_register"] == "ok"
    assert {c.check: c.severity for c in run_health.integrity(db, root=repo)}["run_history_missing"] == "ok"

    again = run(repo, "--db", str(db), "recover-scores", "--run", run_id, "--from-db", str(old), "--apply")
    assert again.returncode == 0
    assert "jobs 0, pipeline_runs 0, run_checks 0, job_flags 0, jev_calls 0, run_events 0" in again.stdout
    assert "'updated': 0" in again.stdout, "a second recovery changes nothing"
    assert q(db, "SELECT COUNT(*) FROM jev_calls") == q(old, "SELECT COUNT(*) FROM jev_calls")


def test_recover_scores_without_csvs_rebuilds_them_from_the_stats_files(repo: Path):
    db, run_id = run_outside(repo)
    want = dict(q(db, "SELECT ref_id, status FROM jobs"))
    _lose_the_database(db, db.with_name("old.sqlite"))
    shutil.rmtree(repo / "exports" / "packs" / "CSV")
    proc = run(repo, "--db", str(db), "recover-scores", "--run", run_id, "--apply")
    assert "Scores from stats files" in proc.stdout
    assert dict(q(db, "SELECT ref_id, status FROM jobs")) == want
    assert q(db, "SELECT COUNT(*) FROM jobs WHERE json_extract(metadata_json, '$.fit_224712_file') LIKE ?",
             f"run_{run_id}_%") == [(sum(s == 'Pending Review' or s == 'Skip' for s in want.values()),)]


@pytest.fixture
def client(repo: Path, monkeypatch):
    db, run_id = run_outside(repo)
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: db)
    monkeypatch.setattr(api, "ROOT", repo)
    monkeypatch.setattr(api, "LOG_DIR", repo / "logs")
    monkeypatch.setattr(api, "LAUNCHES", repo / "logs" / "api_launches.json")
    c = TestClient(api.app)
    c.db, c.run_id = db, run_id
    return c


def test_the_api_serves_events_the_full_log_and_never_an_empty_main_log(client):
    ev = client.get(f"/api/runs/{client.run_id}/events").json()
    assert ev["events"][0]["step"] == "start" and ev["log_file"] and sum(ev["status_after"].values()) == 7
    full = client.get(f"/api/runs/{client.run_id}/log/full?download=true")
    assert full.status_code == 200 and "attachment" in full.headers["content-disposition"]
    assert "----- score: JEV scorer" in full.text
    main = client.get(f"/api/runs/{client.run_id}/log?source=main").json()
    assert main["lines"], "no api_launches.json entry: the run log stands in"
    runs = client.get("/api/runs").json()
    assert runs[0]["scoring"]["seconds"] is not None, "the replay clock of a run without events needs the scorer time"


def test_a_run_from_before_run_logs_gets_a_full_log_built_from_its_child_logs(client):
    detail = json.loads(q(client.db, "SELECT detail_json FROM pipeline_runs WHERE run_id = ?", client.run_id)[0][0])
    Path(detail.pop("run_log")).unlink()
    conn = sqlite3.connect(client.db)
    with conn:
        conn.execute("UPDATE pipeline_runs SET detail_json = ? WHERE run_id = ?", (json.dumps(detail), client.run_id))
        conn.execute("DELETE FROM run_events")
    conn.close()
    text = client.get(f"/api/runs/{client.run_id}/log/full").text
    assert "No run log file for this run" in text and "----- scrape: Bank-only" in text and "Database:" in text
    assert client.get(f"/api/runs/{client.run_id}/log?source=main").json()["lines"]


def test_the_integrity_endpoint_warns_about_a_stray_database(client, repo: Path):
    stray = repo / "database" / "jobs.sqlite"
    orchestrator.RunStore(stray).close()
    body = client.get("/api/integrity").json()
    sev = {c["check"]: c["severity"] for c in body["checks"]}
    assert sev["stray_database"] == "warn" and sev["scores_in_register"] == "ok" and body["health"] == "warn"


def test_the_launch_log_is_found_through_the_run_not_the_pid():
    """A Windows venv python.exe starts the real interpreter as a child: Popen's pid is not the run's pid."""
    src = Path(api.__file__).read_text(encoding="utf-8")
    assert '"JOB_LAUNCH_LOG": rel' in src and '.get("launch_log") == rel' in src
    assert 'run.detail["launch_log"] = os.environ["JOB_LAUNCH_LOG"]' in Path(orchestrator.__file__).read_text(encoding="utf-8")


def test_the_scraper_counts_inserts_and_duplicates_separately(tmp_path: Path, monkeypatch):
    import job_scraper as js
    from job_db import JobDB

    monkeypatch.setattr(js, "COMMITS", js.Counter())
    monkeypatch.setattr(js, "COMMITS_BY_QUERY", {})
    db = JobDB(tmp_path / "jobs.sqlite")
    job = {"source": "seek", "link": "https://www.seek.com.au/job/111", "title": "Analyst", "company": "Co",
           "description": "duties " * 60, "keyword": "q1", "lane": "l"}
    seen: set = set()
    js._commit_new(db, job, seen)
    js._commit_new(db, {**job, "link": "https://www.seek.com.au/job/222"}, seen)
    db.close()
    assert js.COMMITS == {"inserted": 1, "soft_dupe": 1}
    assert js.COMMITS_BY_QUERY == {"q1": {"inserted": 1, "soft_dupe": 1}}
