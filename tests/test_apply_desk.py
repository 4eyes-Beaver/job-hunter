"""Apply desk: the In queue status, the queue writer, and the hand-off to Claude Code (user decision 2026-12-01)."""
import csv
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import apply_desk  # noqa: E402
from job_db import JobDB, ProtectedStatusError  # noqa: E402
from test_api import client  # noqa: E402,F401  (fixture)

REF = "80000000"
KEY = {"base_url": f"https://www.seek.com.au/job/{REF}", "ref_id": REF}


@pytest.fixture
def desk(tmp_path, monkeypatch):
    d = tmp_path / "apply_desk"
    monkeypatch.setenv("APPLY_DESK_DIR", str(d))
    return d


def rows(desk):
    return list(csv.DictReader((desk / "queue.csv").open(encoding="utf-8")))


def set_state(desk, state):
    data = rows(desk)
    data[0]["state"] = state
    with (desk / "queue.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=apply_desk.FIELDS)
        w.writeheader()
        w.writerows(data)


def status_of(path, ref=REF):
    with JobDB(path) as db:
        return db.get(f"https://www.seek.com.au/job/{ref}", ref)["status"]


def test_add_to_queue_writes_inbox_and_row_and_sets_in_queue(client, desk):
    c, path = client
    r = c.post("/api/apply-desk/queue", json=KEY)
    assert r.status_code == 200 and r.json()["state"] == "queued"
    uid = apply_desk.make_uid(KEY["base_url"], REF)
    assert "duties 0" in (desk / "inbox" / uid / "jd.md").read_text(encoding="utf-8")
    assert json.loads((desk / "inbox" / uid / "meta.json").read_text(encoding="utf-8"))["ref_id"] == REF
    assert [x["state"] for x in rows(desk)] == ["queued"]
    assert status_of(path) == "In queue"


def test_adding_twice_changes_nothing(client, desk):
    c, _ = client
    c.post("/api/apply-desk/queue", json=KEY)
    before = (desk / "queue.csv").read_text(encoding="utf-8")
    assert c.post("/api/apply-desk/queue", json=KEY).status_code == 200
    assert (desk / "queue.csv").read_text(encoding="utf-8") == before


def test_applied_and_passed_jobs_cannot_be_queued(client, desk):
    c, _ = client
    for ref in ("80000001", "80000002"):
        r = c.post("/api/apply-desk/queue", json={"base_url": f"https://www.seek.com.au/job/{ref}", "ref_id": ref})
        assert r.status_code == 409
    assert not (desk / "queue.csv").exists()


def test_the_generic_status_route_refuses_in_queue(client, desk):
    c, path = client
    assert c.post("/api/status", json={**KEY, "status": "In queue"}).status_code == 422
    assert status_of(path) != "In queue"


def test_remove_before_start_restores_the_earlier_status(client, desk):
    c, path = client
    k3 = {"base_url": "https://www.seek.com.au/job/80000003", "ref_id": "80000003"}
    assert c.post("/api/apply-desk/queue", json=k3).status_code == 200
    assert status_of(path, "80000003") == "In queue"
    assert c.delete("/api/apply-desk/queue", params=k3).status_code == 200
    assert status_of(path, "80000003") == "Pending Review"
    assert rows(desk) == []


def test_remove_after_claude_code_started_is_refused(client, desk):
    c, path = client
    c.post("/api/apply-desk/queue", json=KEY)
    set_state(desk, "grilling")
    assert c.delete("/api/apply-desk/queue", params=KEY).status_code == 409
    assert status_of(path) == "In queue"


def test_a_done_job_returns_to_apply_after_sync_and_applied_stamps_file_hashes(client, desk):
    c, path = client
    c.post("/api/apply-desk/queue", json=KEY)
    uid = apply_desk.make_uid(KEY["base_url"], REF)
    out = desk / "Old" / f"2026-12-01_{uid}" / "out"
    out.mkdir(parents=True)
    (out / "CV - Co 0 - Process Analyst 0 - 01122026.pdf").write_bytes(b"cv")
    (out / "result.json").write_text(json.dumps({"keyword_pct": 80}), encoding="utf-8")
    set_state(desk, "done")
    shutil.rmtree(desk / "inbox" / uid)
    assert c.get("/api/apply-desk", params=KEY).json()["result"] == {"keyword_pct": 80}
    assert status_of(path) == "In queue", "a read must not move the job"
    assert c.post("/api/apply-desk/sync").json() == {"moved": 1}
    assert status_of(path) == "Apply"
    assert c.post("/api/status", json={**KEY, "status": "Applied"}).status_code == 200
    with JobDB(path) as db:
        stamp = db.get(KEY["base_url"], REF)["metadata"]["apply_desk"]
    assert set(stamp["files"]) == {"CV - Co 0 - Process Analyst 0 - 01122026.pdf", "result.json"}
    assert len(next(iter(stamp["files"].values()))) == 64


def test_other_writers_cannot_move_an_in_queue_row(client, desk):
    c, path = client
    c.post("/api/apply-desk/queue", json=KEY)
    with JobDB(path) as db:
        with pytest.raises(ProtectedStatusError):
            db.set_status(KEY["base_url"], REF, "New")
        with pytest.raises(ProtectedStatusError):
            db.set_status(KEY["base_url"], REF, "Passed", by="jev")


def test_in_queue_rows_are_not_auto_passed(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    db.ingest({"source": "seek", "link": "https://www.seek.com.au/job/1", "title": "t", "company": "c",
               "description": "d " * 60})
    row = db.query_jobs()[0]
    db.set_status(row["base_url"], row["ref_id"], "In queue", force=True)
    assert db.auto_pass_stale(datetime(2030, 1, 1, tzinfo=timezone.utc)) == []


def test_a_job_with_no_description_is_refused(client, desk):
    c, path = client
    with JobDB(path) as db:
        db.conn.execute("UPDATE jobs SET description = '' WHERE ref_id = ?", (REF,))
        db.conn.commit()
    assert c.post("/api/apply-desk/queue", json=KEY).status_code == 422
    assert status_of(path) != "In queue"
