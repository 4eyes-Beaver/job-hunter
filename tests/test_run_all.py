"""run-all end to end in a copy of the repo, with the browser and the LLM replaced by fakes."""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from job_db import JobDB

REPO = Path(__file__).resolve().parents[1]

FAKE_SCRAPER = r'''
import argparse, json, os, sys
from job_db import JobDB
p = argparse.ArgumentParser()
p.add_argument("--week"); p.add_argument("--limit"); p.add_argument("--boards")
p.add_argument("--max-queries"); p.add_argument("--headless", action="store_true")
p.add_argument("--db", required=True)  # the orchestrator always names the run database
a = p.parse_args()
print("Database: " + a.db)
if os.environ.get("FAKE_SCRAPE_LEAK"):
    print("debug: key " + os.environ["TYPESAFE_API_KEY"] + " TYPESAFE_API_KEY=" + os.environ["TYPESAFE_API_KEY"])
with open("scrape_calls.txt", "a") as fh:
    fh.write(a.week + "\n")
if os.environ.get("FAKE_SCRAPE_FAIL") == a.week:
    sys.exit(3)
if os.environ.get("FAKE_SCRAPE_HANG"):
    import time; time.sleep(120)
db = JobDB(a.db)
base = {"banks": 1000, "ANZSCO 224712": 2000, "AI Enablement": 3000}[a.week]
new = 0
for i, ref in enumerate([base + 1, base + 2, 9999]):
    if ref in {int(r) for r in db.load_ref_ids("seek")}:
        continue
    try:
        db.register({"source": "seek", "link": f"https://www.seek.com.au/job/{ref}", "title": f"{a.week} role {i}",
                     "company": f"Co {ref}", "description": f"duties {ref} " * 30, "keyword": a.week, "lane": a.week})
        new += 1
    except Exception as error:
        print("insert skipped:", error)
print("PROGRESS_JSON " + json.dumps({"phase": "done", "new_jobs": 3, "found": 3, "inserted": new, "failures": [],
                                     "commits": {"inserted": new, "soft_dupe": 3 - new}, "database": a.db,
                                     "by_query_commits": {a.week + " q": {"inserted": new, "soft_dupe": 3 - new}}}))
'''

FAKE_SCORER = r'''
import itertools
import os
import sys
import time

import jev_scorer as s
from real_jev_scorer import *  # noqa: F401,F403 - run_health reads decide() and the thresholds from here

time.sleep = lambda seconds: None
_n = itertools.count()


def fake_ask(client, job, calls=None):
    calls = [] if calls is None else calls
    if os.environ.get("FAKE_LLM_DOWN"):
        calls.append({"question_set": "ad", "error_category": "other", "latency_ms": 1})
        raise ConnectionError("JEV is down")
    if os.environ.get("FAKE_LLM_401"):
        calls.append({"question_set": "ad", "error_category": "auth", "latency_ms": 1})
        raise PermissionError("401 Unauthorized")
    odd = int(job["ref_id"]) % 2
    if os.environ.get("FAKE_CANARY_FLIP") and "--canary" in sys.argv:
        odd = 1 - odd  # JEV behaviour changed: every golden decision flips
    a = {f"anzsco_{k}": {"type": "noul", "noul": 0.9} for k in {**s.ANZSCO_CORE, **s.ANZSCO_CONTEXT}}
    hard = s.HARD_DISQUALIFIERS[0]  # only a hard disqualifier rejects
    a.update({k: {"type": "noul", "noul": 0.9 if odd and k == hard else 0.0} for k in s.DISQUALIFIERS})
    a.update(family={"type": "choice", "choice": "methods_process_improvement"}, fs={"type": "noul", "noul": 0.1},
             fit={"type": "score", "score": 2.0})
    model = os.environ.get("FAKE_MODEL", "jev-fake")
    for name in ("ad", "fit"):
        got = {k: v for k, v in a.items() if (k == "fit") == (name == "fit")}
        calls.append({"question_set": name, "model": model, "answers": got, "error_category": "",
                      "latency_ms": 5, "tokens": 1})
    return {"answers": a, "model": model, "input_tokens": 1}


s.ask = fake_ask
s._client = lambda: None
if __name__ == "__main__":
    sys.exit(s.main())
'''


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    for name in ("job_db.py", "pipeline.py", "orchestrator.py", "import_scores.py", "jev_rubric.py", "jev_key.py", "jev_calls.py", "jev_filters.py", "jev_rules.py", "match_tier.py",
                 "run_health.py", "run_log.py", "recover_scores.py", "jd_refetch.py"):
        shutil.copy(REPO / name, tmp_path / name)
    shutil.copy(REPO / "jev_scorer.py", tmp_path / "real_jev_scorer.py")
    (tmp_path / "jev_scorer.py").write_text(FAKE_SCORER.replace("import jev_scorer as s", "import real_jev_scorer as s"))
    (tmp_path / "job_scraper.py").write_text(FAKE_SCRAPER)
    (tmp_path / "database").mkdir()
    shutil.copy(REPO / "database" / "banks_sydney.json", tmp_path / "database" / "banks_sydney.json")
    (tmp_path / "eval" / "jev").mkdir(parents=True)
    golden = {"jobs": [{"ref_id": r, "label": lab} for r, lab in (("1001", "Y"), ("1002", "N"), ("2001", "B"))]}
    (tmp_path / "eval" / "jev" / "canary.json").write_text(json.dumps(golden))
    return tmp_path


def run(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    full_env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    full_env.update({"TYPESAFE_API_KEY": "fake-key", **env})
    return subprocess.run(
        [sys.executable, "pipeline.py", *args], cwd=repo, env=full_env, capture_output=True, text=True, timeout=120
    )


def last_run(repo: Path, run_id: str | None = None) -> dict:
    conn = sqlite3.connect(repo / "database" / "jobs.sqlite")
    conn.row_factory = sqlite3.Row
    row = (conn.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone() if run_id else
           conn.execute("SELECT * FROM pipeline_runs ORDER BY started_at DESC, run_id DESC LIMIT 1").fetchone())
    conn.close()
    return {**dict(row), "detail": json.loads(row["detail_json"])}


def statuses(repo: Path) -> dict[str, str]:
    conn = sqlite3.connect(repo / "database" / "jobs.sqlite")
    rows = conn.execute("SELECT ref_id, status FROM jobs").fetchall()
    conn.close()
    return dict(rows)


def waiting(repo: Path) -> list[str]:
    return sorted(p.name for p in (repo / "exports" / "packs").glob("run_*.json"))


def archived(repo: Path) -> list[str]:
    return sorted(p.name for p in (repo / "exports" / "packs" / "OLD").glob("run_*.json"))


def test_one_click_scrapes_all_cards_then_scores_imports_and_archives(repo: Path):
    proc = run(repo, "run-all")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r = last_run(repo)
    assert r["state"] == "done"
    assert {n: s["state"] for n, s in r["detail"]["streams"].items()} == {
        "Bank-only": "ok", "ANZSCO 224712": "ok", "AI Enablement": "ok"}
    assert sorted((repo / "scrape_calls.txt").read_text().split("\n")[:-1]) == ["AI Enablement", "ANZSCO 224712", "banks"]
    assert r["detail"]["packed_jobs"] == 7, "three cards x two own rows + one shared row inserted once"
    assert waiting(repo) == [] and len(archived(repo)) == 1, "pack moves to OLD only after import"
    assert r["detail"]["scoring"]["imported_jobs"] == 7
    assert set(statuses(repo).values()) == {"Skip", "Pending Review"}, "a JEV reject is Skip, never Passed"
    with sqlite3.connect(repo / "database" / "jobs.sqlite") as conn:
        calls = conn.execute("SELECT run_id, call_kind, COUNT(*) FROM jev_calls GROUP BY 1, 2 ORDER BY 2").fetchall()
    assert [(k, n) for _, k, n in calls if k != "canary"] == [("ad", 7), ("fit", 7)], "every JEV call is stored"
    assert {rid for rid, _, _ in calls} == {r["run_id"]}, "with the run that made it"


def test_scoring_failure_keeps_pack_waiting_and_resume_finishes_without_rescraping(repo: Path):
    proc = run(repo, "run-all", FAKE_LLM_DOWN="1")
    assert proc.returncode == 1
    r = last_run(repo)
    assert (r["state"], r["detail"]["failed_step"]) == ("failed", "scoring")
    assert len(waiting(repo)) == 1 and archived(repo) == [], "a failed score must not archive the pack"
    assert set(statuses(repo).values()) == {"New"}

    proc = run(repo, "run-all", "--resume", r["run_id"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r2 = last_run(repo)
    assert (r2["run_id"], r2["state"]) == (r["run_id"], "done")
    assert waiting(repo) == [] and len(archived(repo)) == 1
    assert len((repo / "scrape_calls.txt").read_text().splitlines()) == 3, "resume did not scrape again"


def test_one_failed_card_is_retried_then_skipped_without_blocking_the_others(repo: Path):
    proc = run(repo, "run-all", FAKE_SCRAPE_FAIL="banks")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r = last_run(repo)
    bank = r["detail"]["streams"]["Bank-only"]
    assert (bank["state"], bank["attempts"], bank["rc"]) == ("failed", 2, 3)
    assert r["state"] == "done" and r["detail"]["packed_jobs"] == 5


def test_missing_jev_key_fails_scoring_before_the_scorer_runs(repo: Path):
    proc = run(repo, "run-all", "--categories", "AI Enablement", TYPESAFE_API_KEY="")
    assert proc.returncode == 1
    r = last_run(repo)
    assert "set TYPESAFE_API_KEY or JEV_API_KEY" in r["error"]
    assert len(waiting(repo)) == 1
    assert "rc" not in r["detail"].get("scoring", {}), "the scorer process never started"


def run_id_of(proc: subprocess.CompletedProcess) -> str:
    """Two runs can start in the same second, so take the id from the run's own output, not from a sort."""
    return re.search(r"^\[run (\S+)\] health", proc.stdout, re.M).group(1)


def checks(repo: Path, run_id: str) -> dict[str, dict]:
    conn = sqlite3.connect(repo / "database" / "jobs.sqlite")
    conn.row_factory = sqlite3.Row
    rows = conn.execute('SELECT * FROM run_checks WHERE run_id = ?', (run_id,)).fetchall()
    conn.close()
    return {r["check"]: dict(r) for r in rows}


def test_a_healthy_run_writes_ok_checks_and_records_the_canary_baseline(repo: Path):
    (repo / "health_thresholds.json").write_text(json.dumps({"accept_rate_warn": 0.9, "accept_rate_fail": 0.9}))
    proc = run(repo, "run-all")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r = last_run(repo, run_id_of(proc))
    c = checks(repo, r["run_id"])
    assert {k: v["detail"] for k, v in c.items() if v["severity"] == "fail"} == {}
    assert c["trace_scored"]["value"] == 7 and c["trace_archive"]["severity"] == "ok"
    assert c["drift_accept_rate"]["severity"] == "ok" and c["drift_accept_rate"]["value"] == pytest.approx(4 / 7)
    assert c["canary"]["severity"] == "ok" and "Baseline recorded" in c["canary"]["detail"]
    assert c["jev_model"]["observed"] == "jev-fake"
    assert (repo / "database" / "canary_baseline.json").exists()


def test_a_flipped_canary_is_a_fail_row_and_the_run_stays_done(repo: Path):
    assert run(repo, "run-all").returncode == 0
    proc = run(repo, "run-all", FAKE_CANARY_FLIP="1")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    r = last_run(repo, run_id_of(proc))
    c = checks(repo, r["run_id"])
    assert r["state"] == "done", "a check never changes the run state"
    assert c["canary"]["severity"] == "fail", c["canary"]["detail"]
    assert "JEV behaviour changed" in c["canary"]["detail"] and "1001 reject -> accept" in c["canary"]["detail"]


def _baseline(repo: Path) -> tuple[Path, dict]:
    path = repo / "database" / "canary_baseline.json"
    return path, json.loads(path.read_text(encoding="utf-8"))


def _run_log(repo: Path, run_id: str) -> str:
    return (repo / "database" / "run_logs" / f"run_{run_id}.log").read_text(encoding="utf-8")


def test_the_baseline_keeps_the_rules_fingerprint_and_the_model(repo: Path):
    assert run(repo, "run-all").returncode == 0
    _, base = _baseline(repo)
    entry = base["1001"]
    assert set(entry["fingerprint"]) == {"rules", "prompts"} and entry["model"] == "jev-fake" and entry["recorded_run"]


def test_a_flip_after_a_rules_change_is_a_warning_and_the_log_names_the_job(repo: Path):
    assert run(repo, "run-all").returncode == 0
    path, base = _baseline(repo)
    for e in base.values():
        e["fingerprint"]["rules"] = "old-rules"
    base["1001"]["decision"] = "accept"
    path.write_text(json.dumps(base), encoding="utf-8")
    proc = run(repo, "run-all")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    rid = run_id_of(proc)
    c = checks(repo, rid)["canary"]
    assert c["severity"] == "warn" and "rules changed since baseline" in c["detail"] and "1001 accept -> reject" in c["detail"]
    assert json.loads(path.read_text(encoding="utf-8")) == base, "the baseline is never overwritten by a run"
    log = _run_log(repo, rid)
    assert "[canary] WARN" in log and "1001 accept -> reject" in log


def test_a_flip_with_the_same_rules_writes_the_flip_to_the_run_log(repo: Path):
    assert run(repo, "run-all").returncode == 0
    proc = run(repo, "run-all", FAKE_CANARY_FLIP="1")
    log = _run_log(repo, run_id_of(proc))
    assert "[canary] ERROR JEV behaviour changed on the golden jobs" in log and "1001 reject -> accept" in log


def test_a_legacy_baseline_without_a_fingerprint_warns(repo: Path):
    assert run(repo, "run-all").returncode == 0
    path, base = _baseline(repo)
    for e in base.values():
        e.pop("fingerprint")
    base["1001"]["decision"] = "accept"
    path.write_text(json.dumps(base), encoding="utf-8")
    proc = run(repo, "run-all")
    c = checks(repo, run_id_of(proc))["canary"]
    assert c["severity"] == "warn" and "rules unknown" in c["detail"]


def test_rebaseline_canary_records_the_current_behaviour_and_keeps_the_old_file(repo: Path):
    assert run(repo, "run-all").returncode == 0
    path, before = _baseline(repo)
    proc = subprocess.run([sys.executable, "run_health.py", "--rebaseline-canary"], cwd=repo, capture_output=True,
                          text=True, timeout=120, env={**os.environ, "TYPESAFE_API_KEY": "fake-key", "FAKE_CANARY_FLIP": "1"})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    _, after = _baseline(repo)
    assert after["1001"]["decision"] != before["1001"]["decision"] and after["1001"]["recorded_run"].startswith("rebaseline_")
    assert json.loads(path.with_name(path.name + ".bak").read_text(encoding="utf-8")) == before


def test_a_model_change_between_runs_is_a_warning(repo: Path):
    assert run(repo, "run-all").returncode == 0
    proc = run(repo, "run-all", FAKE_MODEL="jev-next")
    assert proc.returncode == 0
    c = checks(repo, run_id_of(proc))
    assert c["jev_model"]["severity"] == "warn" and "jev-fake to jev-next" in c["jev_model"]["detail"]


def test_a_failed_scoring_step_shows_in_the_trace_and_the_error_categories(repo: Path):
    proc = run(repo, "run-all", FAKE_LLM_401="1")
    assert proc.returncode == 1
    c = checks(repo, run_id_of(proc))
    assert c["trace_scored"]["severity"] == "fail" and c["trace_scored"]["detail"].startswith("0 of 7")
    assert c["jev_errors"]["severity"] == "fail" and "7 auth" in c["jev_errors"]["detail"]
    assert "canary" not in c, "no canary on a failed run"


def test_the_default_accept_band_fails_a_run_that_accepts_far_above_the_eval_baseline(repo: Path):
    proc = run(repo, "run-all")
    assert proc.returncode == 0
    c = checks(repo, run_id_of(proc))
    assert c["drift_accept_rate"]["severity"] == "fail" and "57.1% of 7" in c["drift_accept_rate"]["detail"]


def test_run_all_packs_old_and_newly_scraped_new_jobs_from_the_env_database(repo: Path, tmp_path_factory):
    real = tmp_path_factory.mktemp("local_only") / "jobs.sqlite"
    with JobDB(real) as db:
        for ref in (5001, 5002):
            db.register({"source": "seek", "link": f"https://www.seek.com.au/job/{ref}", "title": f"old {ref}",
                         "company": f"Old {ref}", "description": f"duties {ref} " * 30, "keyword": "x", "lane": "x"})
    with JobDB(repo / "database" / "jobs.sqlite") as stray:
        stray.conn.execute("SELECT 1")
    proc = run(repo, "run-all", JOB_DB_PATH=str(real))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    conn = sqlite3.connect(real)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 1").fetchone()
    detail = json.loads(row["detail_json"])
    left = conn.execute("SELECT COUNT(*) FROM jobs WHERE status = 'New'").fetchone()[0]
    conn.close()
    assert sum(s["new_jobs"] for s in detail["streams"].values()) == 7, "new jobs = rows inserted, not rows found"
    assert detail["packed_jobs"] == 9, "2 already New + 7 scraped in this run"
    assert left == 0
    with sqlite3.connect(repo / "database" / "jobs.sqlite") as conn:
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0, "nothing goes to the stray database"
