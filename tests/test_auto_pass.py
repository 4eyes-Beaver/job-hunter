"""Auto-pass: a Pending Review row nobody triaged for 14 days goes to Passed with a marker (user decision, 2026-11-29).
The marker keeps it out of every analysis that treats Passed as your own "no"."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import impact  # noqa: E402
from job_db import JobDB  # noqa: E402

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)


def put(db, ref, days_ago, status="Pending Review", history=True):
    at = (NOW - timedelta(days=days_ago)).isoformat()
    meta = {"status_history": [{"at": at, "from": "New", "to": status, "by": "jev"}]} if history else {}
    db.conn.execute(
        "INSERT INTO jobs (base_url, ref_id, cluster, title, company, status, first_seen_at, last_seen_at, metadata_json)"
        " VALUES (?, ?, 'seek', 't', 'c', ?, ?, ?, ?)", (f"https://x/{ref}", ref, status, at, at, json.dumps(meta)))
    db.conn.commit()


def get(db, ref):
    return db.get(f"https://x/{ref}", ref)


def test_a_row_pending_more_than_14_days_is_passed_with_a_system_marker(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    put(db, "old", 15)
    put(db, "fresh", 13)
    moved = db.auto_pass_stale(NOW)
    assert [m["ref_id"] for m in moved] == ["old"]
    old, fresh = get(db, "old"), get(db, "fresh")
    assert (old["status"], fresh["status"]) == ("Passed", "Pending Review")
    last = old["metadata"]["status_history"][-1]
    assert (last["by"], last["note"]) == ("system", "auto, 14 days")
    assert old["metadata"]["auto_passed_at"]


def test_the_clock_falls_back_to_first_seen_when_the_row_has_no_history(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    put(db, "legacy", 20, history=False)
    assert [m["ref_id"] for m in db.auto_pass_stale(NOW)] == ["legacy"]


def test_other_statuses_are_never_auto_passed(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    put(db, "a", 40, status="Applied")
    put(db, "s", 40, status="Skip")
    assert db.auto_pass_stale(NOW) == []


def test_an_auto_pass_is_not_your_verdict(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    put(db, "old", 15)
    put(db, "mine", 1)
    db.set_status("https://x/mine", "mine", "Passed", by="user")
    db.auto_pass_stale(NOW)
    assert impact._user_verdict(get(db, "old")) is None
    assert impact._user_verdict(get(db, "mine")) == "no"


def test_moving_out_of_an_auto_pass_clears_the_marker(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    put(db, "old", 15)
    db.auto_pass_stale(NOW)
    db.set_status("https://x/old", "old", "Apply", force=True, by="user")
    assert "auto_passed_at" not in get(db, "old")["metadata"]
    assert impact._user_verdict(get(db, "old")) == "yes"
