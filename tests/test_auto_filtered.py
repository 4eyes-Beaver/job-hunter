"""Likely Auto-Filtered: an application with no answer after 30 days (user decision, 2026-11-29).
Applied over 14 days is No Reply after applied. Over 30 days it is Likely Auto-Filtered, and follow-up stops."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import impact  # noqa: E402
from job_db import JobDB, normalize_status  # noqa: E402

NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)


def put(db, ref, days_ago, status):
    at = (NOW - timedelta(days=days_ago)).isoformat()
    db.conn.execute(
        "INSERT INTO jobs (base_url, ref_id, cluster, title, company, status, first_seen_at, last_seen_at, metadata_json)"
        " VALUES (?, ?, 'seek', 't', 'c', ?, ?, ?, ?)", (f"https://x/{ref}", ref, status, at, at, json.dumps({"applied_at": at})))
    db.conn.commit()


def status(db, ref):
    return db.get(f"https://x/{ref}", ref)["status"]


def test_the_status_name_and_aliases_are_known():
    assert normalize_status("likely auto-filtered") == "Likely Auto-Filtered"
    assert normalize_status("auto filtered") == "Likely Auto-Filtered"


def test_promotion_uses_14_days_for_no_reply_and_30_days_for_auto_filtered(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    put(db, "a10", 10, "Applied")
    put(db, "a20", 20, "Applied")
    put(db, "a40", 40, "Applied")
    put(db, "n40", 40, "No Reply after applied")
    put(db, "n20", 20, "No Reply after applied")
    put(db, "r40", 40, "Rejected")
    db.promote_no_reply(NOW)
    got = {r: status(db, r) for r in ("a10", "a20", "a40", "n40", "n20", "r40")}
    assert got == {"a10": "Applied", "a20": "No Reply after applied", "a40": "Likely Auto-Filtered",
                   "n40": "Likely Auto-Filtered", "n20": "No Reply after applied", "r40": "Rejected"}


def test_an_auto_filtered_job_is_still_an_application_without_a_reply(tmp_path):
    db = JobDB(tmp_path / "j.sqlite")
    put(db, "a40", 40, "Applied")
    db.promote_no_reply(NOW)
    r = db.get("https://x/a40", "a40")
    assert impact.applied(r) and not impact.replied(r)
    assert r["metadata"]["applied_at"], "the application date stays"
