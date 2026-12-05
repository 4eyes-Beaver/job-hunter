"""The HTTP contract job-ops-system relies on: reads never write, bulk keeps locked rows, runs are detached."""
from __future__ import annotations

import hashlib
import sys
import types

import pytest

try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import jev_key  # noqa: E402
from job_db import JobDB, ProtectedStatusError  # noqa: E402

ANSWERS = ('{"anzsco_t4":0.9,"anzsco_t5":0.2,"anzsco_t6":0.8,"anzsco_t7":0.1,"anzsco_t8":0.1,'
           '"anzsco_t1":0.7,"anzsco_t2":0.1,"anzsco_t3":0.1,"ex_ict":0.6,"ex_engineer":0.1,"ex_product":0.1,'
           '"ex_manager":0.1,"ex_consult":0.1,"ex_line_manager":0.1,"family":"methods_process_improvement",'
           '"fs":0.1,"fit":3}')


def _job(i: int) -> dict:
    return {"source": "seek", "link": f"https://www.seek.com.au/job/{80000000 + i}", "title": f"Process Analyst {i}",
            "company": f"Co {i}", "description": f"duties {i} " * 30}


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setenv("JOB_DB_PATH", str(path))
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    monkeypatch.setattr(jev_key, "load", lambda *a: False)
    with JobDB(path) as db:
        for i in range(6):
            db.ingest(_job(i), extra_metadata={"lane": "methods", "search_mode": "banks", "keyword": "process"})
        rows = {r["ref_id"]: r for r in db.query_jobs()}
        db.merge_metadata(rows["80000000"]["base_url"], "80000000",
                          {"anzsco_224712_score": 61, "fit_224712_score": 68.8, "jev_decision": "accept",
                           "jev_answers": ANSWERS})
        db.set_status(rows["80000001"]["base_url"], "80000001", "Passed", force=True)
        db.set_status(rows["80000002"]["base_url"], "80000002", "Applied", force=True)
        db.merge_metadata(rows["80000002"]["base_url"], "80000002", {"applied_at": "2020-01-01T00:00:00+00:00"},)
        db.set_status(rows["80000003"]["base_url"], "80000003", "Pending Review", force=True)
    yield TestClient(api.app), path


def _digest(path) -> str:
    with JobDB(path) as db:
        dump = db.conn.execute("SELECT * FROM jobs ORDER BY base_url, ref_id").fetchall()
    return hashlib.sha256(repr([tuple(r) for r in dump]).encode()).hexdigest()


def _key(ref: str) -> dict:
    return {"base_url": f"https://www.seek.com.au/job/{ref}", "ref_id": ref}


def test_read_endpoints_do_not_write_even_with_an_overdue_applied_row(client):
    c, path = client
    before = _digest(path)
    for url in ["/api/counts", "/api/analytics", "/api/facets", "/api/meta", "/api/jobs", "/api/jobs/v2",
                "/api/export.csv", "/api/runs", "/api/runs/live", "/api/scoring",
                "/api/job?base_url=https://www.seek.com.au/job/80000000&ref_id=80000000"]:
        assert c.get(url).status_code == 200, url
    assert _digest(path) == before
    assert c.get("/api/counts").json()["Applied"] == 1
    assert c.get("/api/analytics").json()["no_reply_due"] == 1


def test_promotion_happens_only_on_the_explicit_action(client):
    c, _ = client
    assert c.post("/api/maintenance/promote-no-reply").json()["promoted"] == 1
    assert c.get("/api/counts").json().get("Likely Auto-Filtered") == 1, "the fixture job is years old: over 30 days"
    assert c.post("/api/maintenance/promote-no-reply").json()["promoted"] == 0


def test_bulk_keeps_locked_rows_and_reports_them(client):
    c, _ = client
    items = [_key("80000000"), _key("80000001"), _key("80000003"), _key("99999999")]
    out = c.post("/api/status/bulk", json={"items": items, "status": "New"}).json()
    assert [k["ref_id"] for k in out["updated"]] == []
    assert sorted(k["ref_id"] for k in out["unchanged"]) == ["80000000"]
    assert sorted(k["ref_id"] for k in out["kept_locked"]) == ["80000001", "80000003"]
    assert [k["ref_id"] for k in out["missing"]] == ["99999999"]
    statuses = {r["ref_id"]: r["status"] for r in c.get("/api/jobs").json()}
    assert statuses["80000001"] == "Passed" and statuses["80000003"] == "Pending Review"


def test_your_triage_of_pending_review_passes_but_automation_stays_locked(client):
    """Open question 1: one-step triage from Pending Review for you; scrape, import and reset stay locked."""
    c, path = client
    items = [_key("80000001"), _key("80000003")]
    moved = c.post("/api/status/bulk", json={"items": items, "status": "Watch"}).json()
    assert [k["ref_id"] for k in moved["updated"]] == ["80000003"]
    assert [k["ref_id"] for k in moved["kept_locked"]] == ["80000001"]
    c.post("/api/status/bulk", json={"items": [_key("80000003")], "status": "Pending Review", "unlock": "all"})
    for writer in ("jev", "import", "system", None):
        with JobDB(path) as db, pytest.raises(ProtectedStatusError):
            db.set_status(_key("80000003")["base_url"], "80000003", "Skip", by=writer)
    back_to_new = c.post("/api/status/bulk", json={"items": [_key("80000003")], "status": "New"}).json()
    assert [k["ref_id"] for k in back_to_new["kept_locked"]] == ["80000003"], "New is not a triage move"
    assert c.get("/api/meta").json()["user_forward"]["Pending Review"] == ["Applied", "Apply", "In queue", "Passed", "Skip", "Watch"]
    kept = c.post("/api/status/bulk", json={"items": items, "status": "Interview"}).json()
    assert kept["updated"] == []
    assert sorted(k["ref_id"] for k in kept["kept_locked"]) == ["80000001", "80000003"]
    assert c.post("/api/status/bulk", json={"items": items, "status": "Watch", "unlock": "reviewed"}).status_code == 422
    forced = c.post("/api/status/bulk", json={"items": items, "status": "Watch", "unlock": "all"}).json()
    assert sorted(k["ref_id"] for k in forced["updated"]) == ["80000001", "80000003"]


def test_unlock_is_per_request_so_the_next_change_is_locked_again(client):
    c, _ = client
    one = [_key("80000003")]
    assert c.post("/api/status/bulk", json={"items": one, "status": "Watch", "unlock": "all"}).json()["updated"]
    c.post("/api/status/bulk", json={"items": one, "status": "Pending Review", "unlock": "all"})
    again = c.post("/api/status/bulk", json={"items": one, "status": "Interview"}).json()
    assert [k["ref_id"] for k in again["kept_locked"]] == ["80000003"]


def test_live_forward_move_needs_no_unlock(client):
    c, _ = client
    out = c.post("/api/status/bulk", json={"items": [_key("80000002")], "status": "Interview"}).json()
    assert [k["ref_id"] for k in out["updated"]] == ["80000002"]


def test_register_filters_sorts_and_pages_over_all_rows(client):
    c, _ = client
    page = c.get("/api/jobs/v2", params={"limit": 2, "offset": 0, "sort": "title", "order": "asc"}).json()
    assert page["total"] == 6 and [r["title"] for r in page["rows"]] == ["Process Analyst 0", "Process Analyst 1"]
    assert c.get("/api/jobs/v2", params={"limit": 2, "offset": 4}).json()["rows"].__len__() == 2
    locked = c.get("/api/jobs/v2", params={"locked": "true"}).json()
    assert {r["lock"] for r in locked["rows"]} == {"protected", "reviewed"}
    assert c.get("/api/jobs/v2", params={"min_anzsco": 50}).json()["total"] == 1
    assert c.get("/api/jobs/v2", params={"status": ["Passed", "Applied"]}).json()["total"] == 2
    assert c.get("/api/jobs/v2", params={"q": "80000004"}).json()["total"] == 1
    assert c.get("/api/jobs/v2", params={"status": "Nope"}).status_code == 422


def test_job_detail_has_evidence_against_the_threshold_and_history(client):
    c, _ = client
    d = c.get("/api/job", params=_key("80000000")).json()
    ev = d["evidence"]
    assert ev["threshold"] == 0.55 and ev["min_core"] == 2
    assert [x["id"] for x in ev["core"] if x["met"]] == ["anzsco_t4", "anzsco_t6"]
    assert [x["id"] for x in ev["disqualifiers"] if x["met"]] == ["ex_ict"]
    assert d["history"][0]["event"] == "first_seen"
    passed = c.get("/api/job", params=_key("80000001")).json()
    assert [(h["from_status"], h["to_status"]) for h in passed["history"] if h["event"] == "status"] == [("New", "Passed")]


def test_export_csv_has_the_full_description(client):
    c, _ = client
    text = c.post("/api/export.csv", json={"items": [_key("80000005")]}).text
    assert text.splitlines()[0].startswith("status,") and ("duties 5 " * 30).strip() in text


def test_old_jobs_route_keeps_its_array_shape(client):
    c, _ = client
    rows = c.get("/api/jobs", params={"status": "New", "limit": 400}).json()
    assert isinstance(rows, list) and {"description", "fit_score", "anzsco_score"} <= set(rows[0])


def test_fit_csv_dry_run_does_not_write(client):
    c, path = client
    before = _digest(path)
    body = b"ref_id,ANZSCO_224712_SCORE\n80000004,0\n80000002,40\n"
    out = c.post("/api/import/fit-csv", files={"files": ("fit.csv", body, "text/csv")},
                 data={"dry_run": "true"}).json()
    assert out["counts"]["updated"] == 1 and out["counts"]["locked"] == 1
    assert _digest(path) == before


def test_run_start_refuses_unknown_categories(client):
    c, _ = client
    assert c.post("/api/runs", json={"categories": ["Moon"]}).status_code == 422


def test_cors_origins_come_from_env(monkeypatch):
    monkeypatch.setenv("JOB_API_CORS_ORIGINS", "https://ops.example, http://x:1")
    assert api.cors_origins() == ["https://ops.example", "http://x:1"]


def test_health_checks_and_job_flags_reach_the_ui_without_writes(client):
    import run_health

    c, path = client
    assert c.get("/api/health/checks").json() == {"run_id": None, "health": None, "checks": []}
    conn = run_health.connect(path)
    run_health.save(conn, "20990101_000000_aaaa", [
        run_health.Check("canary", "fail", "JEV behaviour changed on the golden jobs: 9 accept -> reject", 0.4),
        run_health.Check("input_boards", "warn", "Some boards gave no input: Seek (Bank-only): 0 cards", 1),
        run_health.Check("trace_scored", "ok", "6 of 6 packed rows were scored.", 6),
    ], [run_health.Flag("80000000", "near_threshold", "anzsco_t6 0.58 decides it")],
        {"80000000"})
    conn.close()
    before = _digest(path)
    h = c.get("/api/health/checks").json()
    assert (h["run_id"], h["health"]) == ("20990101_000000_aaaa", "fail")
    assert [x["check"] for x in h["checks"]] == ["canary", "input_boards", "trace_scored"], "fail, warn, ok"
    rows = {r["ref_id"]: r for r in c.get("/api/jobs/v2", params={"limit": 50}).json()["rows"]}
    assert rows["80000000"]["flags"][0]["flag"] == "near_threshold" and rows["80000001"]["flags"] == []
    assert c.get("/api/job", params=_key("80000000")).json()["flags"][0]["run_id"] == "20990101_000000_aaaa"
    assert c.get("/api/runs/nope/checks").status_code == 404
    assert _digest(path) == before


def test_match_tier_filters_sorts_and_counts_on_the_server(client):
    c, path = client
    with JobDB(path) as db:
        db.merge_metadata("https://www.seek.com.au/job/80000004", "80000004", {"anzsco_224712_score": 61, "fit_224712_score": 60})
        db.merge_metadata("https://www.seek.com.au/job/80000005", "80000005", {"anzsco_224712_score": 41, "fit_224712_score": 40.5})
    page = c.get("/api/jobs/v2", params={"sort": "tier", "order": "desc"}).json()
    assert [r["tier"] for r in page["rows"]][:3] == ["top", "highlight", "review"]
    db_rows = c.get("/api/jobs/v2", params={"sort": "tier", "order": "asc"}).json()["rows"]
    assert [r["tier"] for r in db_rows][-3:] == ["review", "highlight", "top"]
    assert page["tier_counts"] == {"top": 1, "highlight": 1, "review": 1, "below": 3}
    only = c.get("/api/jobs/v2", params={"tier": ["highlight", "review"]}).json()
    assert sorted(r["ref_id"] for r in only["rows"]) == ["80000004", "80000005"]
    assert only["tier_counts"]["below"] == 3, "the counts ignore the tier filter so each tab shows its size"
    assert c.get("/api/facets").json()["by_tier"] == {"top": 1, "highlight": 1, "review": 1, "below": 3}
    assert c.get("/api/meta").json()["tiers"] == {"high": 60.0, "mid": 40.0}
    assert c.get("/api/jobs/v2", params={"tier": "great"}).status_code == 422


def test_status_counts_list_every_status_and_add_up_to_all(client):
    import sqlite3
    client, path = client
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE jobs SET status = 'Skip' WHERE ref_id = '80000003'")
        conn.execute("UPDATE jobs SET status = 'No Reply after applied' WHERE ref_id = '80000004'")
    body = client.get("/api/status-counts").json()
    got = {s["status"]: s["count"] for s in body["statuses"]}
    assert got == {"New": 2, "Passed": 1, "Applied": 1, "Skip": 1, "No Reply after applied": 1}
    assert sum(got.values()) == body["total"] == client.get("/api/facets").json()["total"] == 6


def test_flag_filter_by_flag_facet_tier_by_status_and_work_queue(client):
    import run_health

    c, path = client
    assert c.get("/api/jobs/v2", params={"flag": "near_threshold"}).json()["total"] == 0
    first = c.get("/api/facets").json()
    assert first["by_flag"] == {"near_threshold": 0, "fs_disagree": 0, "contradiction": 0}
    assert first["work_queue"] == {"decide": 1, "decide_borderline": 0, "triage": 3, "follow_up": 1, "interview": 0,
                                   "follow_up_after_days": 7}
    conn = run_health.connect(path)
    run_health.save(conn, "20990101_000000_aaaa", [], [
        run_health.Flag("80000003", "near_threshold", "anzsco_t6 0.58 decides it"),
        run_health.Flag("80000000", "fs_disagree", "sources disagree"),
    ], {"80000000", "80000003"})
    conn.close()
    before = _digest(path)
    only = c.get("/api/jobs/v2", params={"flag": "near_threshold"}).json()
    assert [r["ref_id"] for r in only["rows"]] == ["80000003"] and only["total"] == 1
    both = c.get("/api/jobs/v2", params={"flag": ["near_threshold", "fs_disagree"]}).json()
    assert sorted(r["ref_id"] for r in both["rows"]) == ["80000000", "80000003"]
    f = c.get("/api/facets").json()
    assert f["by_flag"] == {"near_threshold": 1, "fs_disagree": 1, "contradiction": 0}
    assert f["work_queue"]["decide_borderline"] == 1
    assert f["tier_by_status"]["Pending Review"] == {"top": 0, "highlight": 0, "review": 0, "below": 1}
    assert sum(sum(t.values()) for t in f["tier_by_status"].values()) == f["total"]
    assert c.get("/api/jobs/v2", params={"flag": "nope"}).status_code == 422
    assert _digest(path) == before


def test_work_queue_follow_up_uses_the_one_applied_at_rule(client):
    """An Applied row with no logged applied_at uses last/first seen (applied_at_of), like the Analytics tracker."""
    import sqlite3
    c, path = client
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE jobs SET status = 'Applied', metadata_json = '{}', "
                     "last_seen_at = '2020-01-01T00:00:00+00:00', first_seen_at = '2020-01-01T00:00:00+00:00' "
                     "WHERE ref_id = '80000004'")
    wq = c.get("/api/facets").json()["work_queue"]
    tracker = {t["ref_id"]: t for t in c.get("/api/analytics").json()["tracker"]}
    assert tracker["80000004"]["stamp"] == "estimated"
    assert wq["follow_up"] == sum(1 for t in tracker.values() if t["status"] == "Applied" and (t["days_open"] or 0) >= 7)
    assert wq["follow_up"] >= 1


def test_funnel_counts_an_interview_that_ended_in_a_rejection(client):
    c, path = client
    key = ("https://www.seek.com.au/job/80000004", "80000004")
    with JobDB(path) as db:
        db.set_status(*key, "Applied", force=True, by="user")
        db.set_status(*key, "Interview", by="user")
        db.set_status(*key, "Rejected", by="user")
    body = c.get("/api/analytics").json()
    assert body["funnel"]["interview"] == 1, "a rejection after the interview keeps interview_at"
    assert body["impact"]["interviews"] == 1 and body["impact"]["replied"] >= 1
    assert len(body["impact"]["applications_per_week"]) == 12
    assert body["impact"]["target_per_week"] == 20 and body["impact"]["applied_this_week"] >= 1
    board = {g["key"]: g for g in body["conversion"]["by_board"]}["seek"]
    assert board["applied"] >= 1 and board["interviews"] == 1 and board["low_n"] is True
    assert set(body["attention"]) == {"stale_pending", "missing_applied_at"}


def test_follow_up_date_and_note_set_clear_and_drive_the_work_queue(client):
    c, path = client
    k = {"base_url": "https://www.seek.com.au/job/80000004", "ref_id": "80000004"}
    with JobDB(path) as db:
        db.set_status(k["base_url"], k["ref_id"], "Applied", force=True, by="user")
    before = c.get("/api/facets").json()["work_queue"]["follow_up"]
    r = c.post("/api/follow-up", json={**k, "follow_up_on": "2020-01-01", "note": "Email the recruiter"})
    assert r.status_code == 200 and r.json()["follow_up_note"] == "Email the recruiter"
    with JobDB(path) as db:
        assert db.get(k["base_url"], k["ref_id"])["status"] == "Applied", "a follow-up never changes the status"
    assert c.get("/api/facets").json()["work_queue"]["follow_up"] == before + 1, "a past date is due"
    t = {x["ref_id"]: x for x in c.get("/api/analytics").json()["tracker"]}["80000004"]
    assert t["follow_up_on"] == "2020-01-01" and t["follow_up_note"] == "Email the recruiter"
    sent = c.post("/api/follow-up", json={**k, "follow_up_on": "2999-01-01", "note": "Sent", "followed_up": True}).json()
    assert sent["followed_up_at"], "Followed up records the time"
    assert c.get("/api/facets").json()["work_queue"]["follow_up"] == before, "a future date snoozes it"
    cleared = c.post("/api/follow-up", json={**k, "follow_up_on": None, "note": ""}).json()
    assert cleared["follow_up_on"] is None and cleared["follow_up_note"] is None
    assert c.post("/api/follow-up", json={**k, "follow_up_on": "31/12/2026"}).status_code == 422
    assert c.post("/api/follow-up", json={**k, "note": "x" * 501}).status_code == 422
    assert c.post("/api/follow-up", json={"base_url": "x", "ref_id": "nope"}).status_code == 404
