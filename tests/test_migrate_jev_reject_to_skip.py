"""migrate_jev_reject_to_skip.py: dry-run writes nothing; --apply backs up, then moves only JEV-set Passed rows."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import jev_calls
import migrate_jev_reject_to_skip as mig
from job_db import JobDB


def _job(i: int) -> dict:
    return {"source": "seek", "link": f"https://www.seek.com.au/job/{70000000 + i}", "title": f"Analyst {i}",
            "company": f"Co {i}", "description": "duties " * 30}


SCORE0 = {"fit_224712_file": "run_1_pack.csv", "fit_224712_score": 0, "anzsco_224712_score": 0, "jev_decision": "reject"}


def _passed_at(db: JobDB, ref: str, at: str, frm: str = "New", by: str | None = None, extra: dict | None = None):
    row = next(r for r in db.query_jobs() if r["ref_id"] == ref)
    entry = {"at": at, "from": frm, "to": "Passed", "force": False, **({"by": by} if by else {})}
    meta = {**(row.get("metadata") or {}), **(extra or {}), "status_history": [entry]}
    db.conn.execute("UPDATE jobs SET status = 'Passed', metadata_json = ? WHERE ref_id = ?", (json.dumps(meta), ref))
    db.conn.commit()


def _call(db: JobDB, ref: str, at: str, decision: str = "reject"):
    row = next(r for r in db.query_jobs() if r["ref_id"] == ref)
    jev_calls.ensure(db.conn)
    jev_calls.write(db.conn, [{"base_url": row["base_url"], "ref_id": ref, "call_kind": "ad", "question_set": "ad",
                               "decision": decision, "created_at": at}])


def _seed(path: Path) -> None:
    with JobDB(path) as db:
        for i in range(9):
            db.ingest(_job(i))
        _passed_at(db, "70000000", "2026-10-01T10:05:00+00:00", extra=SCORE0)
        _call(db, "70000000", "2026-10-01T10:00:00.000+00:00")
        _passed_at(db, "70000001", "2026-10-02T09:00:00+00:00")
        _passed_at(db, "70000002", "2026-10-01T10:05:00+00:00", extra=SCORE0)
        _passed_at(db, "70000003", "2026-10-09T10:00:00+00:00", extra=SCORE0)
        _call(db, "70000003", "2026-10-01T10:00:00.000+00:00")
        _passed_at(db, "70000004", "2026-10-01T10:05:00+00:00", frm="Pending Review", extra=SCORE0)
        _call(db, "70000004", "2026-10-01T10:00:00.000+00:00")
        _passed_at(db, "70000005", "2026-10-01T10:05:00+00:00", extra={"jev_decision": "reject"})
        _passed_at(db, "70000006", "2026-10-01T10:05:00+00:00", by="jev", extra=SCORE0)
        _passed_at(db, "70000007", "2026-10-01T10:05:00+00:00", by="user", extra=SCORE0)
        row = next(r for r in db.query_jobs() if r["ref_id"] == "70000008")
        db.merge_metadata(row["base_url"], "70000008", SCORE0)
        db.conn.execute("UPDATE jobs SET status = 'Passed' WHERE ref_id = '70000008'")
        db.conn.commit()


def _statuses(path: Path) -> dict:
    with sqlite3.connect(path) as conn:
        return dict(conn.execute("SELECT ref_id, status FROM jobs"))


def test_the_rule_sorts_each_passed_row(tmp_path):
    path = tmp_path / "jobs.sqlite"
    _seed(path)
    with sqlite3.connect(path) as conn:
        got = {r["ref_id"]: r["verdict"] for r in mig.scan(conn)}
    assert got == {"70000000": "move", "70000001": "keep", "70000002": "legacy", "70000003": "ambiguous",
                   "70000004": "ambiguous", "70000005": "ambiguous", "70000006": "move", "70000007": "keep",
                   "70000008": "ambiguous"}


def test_dry_run_writes_nothing(tmp_path, capsys):
    path = tmp_path / "jobs.sqlite"
    _seed(path)
    before = path.read_bytes()
    assert mig.main(["--db", str(path)]) == 0
    assert path.read_bytes() == before
    assert not list(tmp_path.glob("*.bak_*"))
    out = capsys.readouterr().out
    assert "move=2 legacy=1 ambiguous=4 keep=2" in out and "Dry-run" in out


def test_apply_backs_up_then_moves_only_the_jev_rows(tmp_path):
    path = tmp_path / "jobs.sqlite"
    _seed(path)
    before = _statuses(path)
    assert mig.main(["--db", str(path), "--apply"]) == 0
    backups = list(tmp_path.glob("jobs.sqlite.bak_*"))
    assert len(backups) == 1 and _statuses(backups[0]) == before
    after = _statuses(path)
    assert {k for k in after if after[k] != before[k]} == {"70000000", "70000006"}
    assert after["70000000"] == after["70000006"] == "Skip"
    with JobDB(path) as db:
        row = next(r for r in db.query_jobs() if r["ref_id"] == "70000000")
    assert row["metadata"]["status_history"][-1] | {"at": ""} == {
        "at": "", "from": "Passed", "to": "Skip", "force": True, "by": "system"}


def test_include_legacy_also_moves_rows_scored_before_jev_calls(tmp_path):
    path = tmp_path / "jobs.sqlite"
    _seed(path)
    mig.main(["--db", str(path), "--apply", "--include-legacy"])
    after = _statuses(path)
    assert sorted(k for k, v in after.items() if v == "Skip") == ["70000000", "70000002", "70000006"]


def test_apply_twice_changes_nothing_the_second_time(tmp_path):
    path = tmp_path / "jobs.sqlite"
    _seed(path)
    mig.main(["--db", str(path), "--apply"])
    once = _statuses(path)
    mig.main(["--db", str(path), "--apply"])
    assert _statuses(path) == once


def test_report_lists_every_passed_row(tmp_path):
    path, report = tmp_path / "jobs.sqlite", tmp_path / "report.csv"
    _seed(path)
    mig.main(["--db", str(path), "--report", str(report)])
    assert len(report.read_text().splitlines()) == 1 + 9
