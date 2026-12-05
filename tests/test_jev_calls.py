"""Every JEV call lands in jev_calls with its probabilities and outcome, and the API reads it back.
No real calls: the client is a fake. The fake key below must never reach the table."""
from __future__ import annotations

import sqlite3
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import api  # noqa: E402
import jev_calls  # noqa: E402
import jev_key  # noqa: E402
import jev_scorer as js  # noqa: E402
from job_db import JobDB  # noqa: E402

FAKE_KEY = "tsk-FAKE-not-a-real-key-0000"
JOB = {"ref_id": "80000001", "cluster": "seek", "company": "Westpac Group", "title": "Process Improvement Manager",
       "description": "Analyse work methods and write procedures. " * 20}


def _answers(core=0.9, dq=0.05, family="methods_process_improvement", fit_probs=None):
    a = {f"anzsco_{k}": {"type": "noul", "noul": core} for k in js.ANZSCO_CORE}
    a.update({f"anzsco_{k}": {"type": "noul", "noul": 0.2} for k in js.ANZSCO_CONTEXT})
    a.update({k: {"type": "noul", "noul": dq} for k in js.DISQUALIFIERS})
    a["family"] = {"type": "choice", "choice": family, "confidence": 0.8,
                   "probabilities": {family: 0.8, "other": 0.2}}
    a["fs"] = {"type": "noul", "noul": 0.9}
    return a


class _Ans:
    def __init__(self, d): self.d = d
    def model_dump(self): return dict(self.d)


class FakeClient:
    def __init__(self, fail_times=0, core=0.9, fit=3.0):
        self.fail_times, self.core, self.fit, self.calls = fail_times, core, fit, 0

    def system_one(self, state, questions, model):
        self.calls += 1
        if self.fail_times:
            self.fail_times -= 1
            raise RuntimeError("429 Too Many Requests")
        if "fit" in questions:
            got = {"fit": {"type": "score", "score": self.fit, "probabilities": {"0": 0.0, "1": 0.05, "2": 0.15, "3": 0.6, "4": 0.2}}}
        else:
            got = _answers(core=self.core)
        return SimpleNamespace(answers={k: _Ans(v) for k, v in got.items()}, model="jev-test-1",
                               usage=SimpleNamespace(input_tokens=1000))


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    with JobDB(path) as d:
        d.ingest({**JOB, "source": "seek", "link": "https://www.seek.com.au/job/80000001"},
                 extra_metadata={"search_mode": "Bank-only"})
    monkeypatch.setenv("JOB_DB_PATH", str(path))
    monkeypatch.setenv("TYPESAFE_API_KEY", FAKE_KEY)
    monkeypatch.setattr(js.time, "sleep", lambda s: None)
    return path


def _rows(path):
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    return [dict(r) for r in c.execute("SELECT * FROM jev_calls ORDER BY id")]


def test_the_16_ad_questions_match_the_scorer():
    ids = [q[0] for q in jev_calls.QUESTIONS]
    assert len(ids) == 16 and sorted(ids) == sorted(js.ad_questions())


def test_one_scored_job_writes_an_ad_and_a_fit_call_with_the_outcome(db, monkeypatch):
    monkeypatch.setenv("JEV_RUN_ID", "run-a")
    rows = js.score_pack(FakeClient(), [JOB])
    assert js.record_calls(rows, [JOB]) == 2
    ad, fit = _rows(db)
    assert (ad["call_kind"], fit["call_kind"]) == ("ad", "fit")
    assert ad["run_id"] == "run-a" and ad["base_url"] and ad["category"] == "Bank-only"
    assert ad["decision"] == "accept" and ad["tier"] == fit["tier"]
    assert fit["fit_level"] == 3.0 and fit["fit_score"] == 75.0 and ad["anzsco_score"] > 60
    assert ad["tier"] == "top"
    assert ad["deciding_question"].startswith("anzsco_t") and ad["deciding_p"] == 0.9
    assert ad["tokens"] == 1000 and ad["latency_ms"] is not None and len(ad["request_hash"]) == 16
    assert ad["fs_roster"] == 1 and ad["desc_truncated"] == 0
    assert '"family":"methods_process_improvement"' in ad["answers_json"]
    assert '"3":0.6' in fit["choice_probs_json"]
    assert "_calls" not in rows[0], "record_calls takes the calls off the CSV row"


def test_failed_attempts_are_rows_with_a_category_and_no_key(db):
    rows = js.score_pack(FakeClient(fail_times=1), [JOB])
    js.record_calls(rows, [JOB])
    got = _rows(db)
    assert [(r["attempt"], r["question_set"], r["error_category"]) for r in got] == [
        (1, "ad", "rate_limit"), (2, "ad", ""), (2, "fit", "")]
    assert got[0]["decision"] is None and got[1]["decision"] == "accept"
    dump = repr(got)
    assert FAKE_KEY not in dump and "Analyse work methods" not in dump, "no key and no ad text in the table"


def test_canary_calls_are_marked_canary(db, monkeypatch):
    golden = [{**JOB, "ref_id": "g1", "cluster": "golden"}]
    rows = js.score_pack(FakeClient(), golden)
    js.record_calls(rows, golden, kind="canary")
    assert {(r["call_kind"], r["question_set"]) for r in _rows(db)} == {("canary", "ad"), ("canary", "fit")}


def test_deciding_probability():
    core, dq = list(js.ANZSCO_CORE), list(js.DISQUALIFIERS)
    a = _answers(core=0.9)
    a["anzsco_t4"]["noul"], a["anzsco_t5"]["noul"] = 0.95, 0.56
    for k in ("t6", "t7", "t8"):
        a[f"anzsco_{k}"]["noul"] = 0.1
    assert jev_calls.deciding(a, 0.55, 2, core, dq, js.ALLOWED_FAMILIES) == (0.56, "anzsco_t5"), "the 2nd core"
    a["ex_ict"]["noul"] = 0.7
    assert jev_calls.deciding(a, 0.55, 2, core, dq, js.ALLOWED_FAMILIES) == (0.7, "ex_ict")
    b = _answers(family="engineering")
    assert jev_calls.deciding(b, 0.55, 2, core, dq, js.ALLOWED_FAMILIES) == (0.8, "family")
    assert jev_calls.deciding({}, 0.55, 2, core, dq, js.ALLOWED_FAMILIES) == (None, None)


def test_api_lists_filters_and_reads_one_call_and_one_job(db, monkeypatch):
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: db)
    monkeypatch.setattr(jev_key, "load", lambda *a: False)
    for run, client in (("run-a", FakeClient()), ("run-b", FakeClient(fail_times=1, core=0.3, fit=0.0))):
        monkeypatch.setenv("JEV_RUN_ID", run)
        js.record_calls(js.score_pack(client, [JOB]), [JOB])
    import run_health
    with sqlite3.connect(db) as conn:
        conn.executescript(run_health.SCHEMA)
        conn.execute("INSERT INTO job_flags VALUES ('80000001', 'near_threshold', 'run-b', 'T5 0.53', 'now')")
    c = TestClient(api.app)
    page = c.get("/api/jev/calls").json()
    assert page["total"] == 5
    assert {r["run_id"]: r["flags"] for r in page["rows"]} == {"run-a": [], "run-b": ["near_threshold"]}
    s = page["summary"]
    assert s["jobs"] == 2 and s["decisions"] == {"accept": 1, "reject": 1, "unknown": 0}
    assert s["errors"] == 1 and s["errors_by_category"] == {"rate_limit": 1}
    assert s["latency_p50_ms"] is not None and sum(s["tiers"].values()) == 2
    assert c.get("/api/jev/calls", params={"run_id": "run-b", "error": "any"}).json()["total"] == 1
    assert c.get("/api/jev/calls", params={"decision": "reject", "kind": "ad"}).json()["total"] == 1
    assert c.get("/api/jev/calls", params={"tier": "top"}).json()["total"] == 2
    assert c.get("/api/jev/calls", params={"since": "2999-01-01"}).json()["total"] == 0
    assert c.get("/api/jev/calls", params={"decision": "maybe"}).status_code == 422
    ad_id = next(r["id"] for r in page["rows"] if r["run_id"] == "run-a" and r["question_set"] == "ad")
    d = c.get(f"/api/jev/calls/{ad_id}").json()
    assert d["pair"]["question_set"] == "fit" and d["pair"]["fit_score"] == 75.0
    assert len(d["questions"]) == 16 and d["threshold"] == 0.55
    fam = next(q for q in d["questions"] if q["id"] == "family")
    assert fam["choice"] == "methods_process_improvement" and fam["p"] == 0.8 and fam["passes"] is True
    assert c.get("/api/jev/calls/999999").status_code == 404
    hist = c.get("/api/jev/job-calls", params={"ref_id": "80000001"}).json()
    assert [h["run_id"] for h in hist] == ["run-a", "run-a", "run-b", "run-b", "run-b"]
    runs = c.get("/api/jev/runs").json()
    assert {r["run_id"] for r in runs} == {"run-a", "run-b"}
    assert FAKE_KEY not in repr(page) + repr(d) + repr(hist)


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs time.tzset to set the scorer time zone; Windows has none")
def test_backfill_rebuilds_rows_from_stats_once(db, tmp_path, monkeypatch):
    import json as _json
    import jev_calls_backfill as bf
    packs = tmp_path / "packs"
    (packs / "STATS").mkdir(parents=True)
    (packs / "OLD").mkdir()
    name = "run_20261025_002817_0ff2_s1_n2.json"
    flat = {f"anzsco_{k}": 0.9 for k in js.ANZSCO_CORE} | {f"anzsco_{k}": 0.2 for k in js.ANZSCO_CONTEXT}
    flat |= {k: 0.05 for k in js.DISQUALIFIERS} | {"family": "methods_process_improvement", "fs": 0.9, "fit": 2.6}
    stats = {"written_at": "2026-10-25T11:28:18", "jobs": [
        {"ref_id": "80000001", "JEV_DECISION": "accept", "FIT_SCORE": 65.0, "ANZSCO_224712_SCORE": 70,
         "financial_services_source": "roster", "jev_model": "jev-1.14.0", "jev_input_tokens": 3900,
         "jev_latency_ms": 180, "jev_answers": _json.dumps(flat), "error_category": ""},
        {"ref_id": "x2", "JEV_DECISION": "unknown", "error_category": "timeout"},
        {"ref_id": "x3", "JEV_DECISION": "unknown", "jev_answers": "{}", "error_category": ""}]}
    (packs / "STATS" / name).write_text(_json.dumps(stats))
    (packs / "OLD" / name).write_text(_json.dumps([JOB]))
    monkeypatch.setattr(bf, "PACKS", packs)
    import time
    monkeypatch.setenv("TZ", "Australia/Sydney")
    time.tzset()
    try:
        assert bf.main(["--db", str(db)]) == 0
        assert bf.main(["--db", str(db)]) == 0
    finally:
        monkeypatch.delenv("TZ")
        time.tzset()
    got = _rows(db)
    assert [(r["call_kind"], r["origin"], r["error_category"]) for r in got] == [
        ("ad", "stats_backfill", ""), ("fit", "stats_backfill", ""), ("ad", "stats_backfill", "timeout")]
    ad = got[0]
    assert ad["run_id"] == "20261025_002817_0ff2" and ad["tier"] == "top" and ad["created_at"].startswith("2026-10-25T00:28:18")
    assert ad["latency_ms"] == 180 and got[1]["latency_ms"] is None and ad["base_url"]
    assert len(got) == 3, "the second run wrote nothing"
