#!/usr/bin/env python3
"""
Move jobs that the JEV scorer set to Passed over to Skip.

Rule since this change: Skip = skipped by JEV (or by your own Skip action), Passed = your own
pass after a manual review, Rejected = the employer rejected you. Before it, a score import
with score 0 (JEV decision "reject") wrote Passed. This script finds those rows and moves them.

Default is a dry-run: it reads the database read-only and writes nothing.
--apply makes a backup first, then writes through JobDB.set_status (the one writer), so each
moved row gets a status_history entry {"from": "Passed", "to": "Skip", "by": "system"}.

Usage:
  python migrate_jev_reject_to_skip.py                         # dry-run, database from --db / JOB_DB_PATH / database/
  python migrate_jev_reject_to_skip.py --report out.csv        # dry-run and write every Passed row with its verdict
  python migrate_jev_reject_to_skip.py --apply                 # backup, then move the "move" rows
  python migrate_jev_reject_to_skip.py --apply --include-legacy  # also move rows scored before jev_calls existed

Detection rule, per row with status Passed:
  1. A status_history entry into Passed with "by" (written since this change) decides:
     by jev / import -> move; by user / system -> keep.
  2. Else the row needs the scorer's own record that the import set the status: metadata
     fit_224712_file is set and fit_224712_score (or anzsco_224712_score) is 0. The import
     writes those fields only after it moved the row. No record -> keep (your own pass).
     jev_decision "reject" without that record -> ambiguous (the import found the row locked).
  3. status_history must show exactly one move into Passed, never a move out of it, and
     that move came from New, Apply or Watch (the only statuses an import moves).
     Otherwise -> ambiguous.
  4. Timing: the move into Passed is within 24 hours after a JEV reject call for the job in
     jev_calls (10 minutes of slack before it, for stats-backfill times) -> move.
     The job has JEV calls but none in that window -> ambiguous.
     The job has no JEV calls (scored before jev_calls existed) -> "legacy": listed as
     ambiguous; moved only with --include-legacy.
Ambiguous rows are never changed. They are listed so you can decide by hand.
"""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import job_db

PASSED, SKIP = job_db.STATUS_PASSED, job_db.STATUS_SKIP
IMPORT_FROM = set(job_db.SCORE_MOVABLE)
SCORER_BY = {job_db.BY_JEV, job_db.BY_IMPORT}
WINDOW_AFTER = timedelta(hours=24)
WINDOW_BEFORE = timedelta(minutes=10)

MOVE, KEEP, AMBIGUOUS, LEGACY = "move", "keep", "ambiguous", "legacy"


@dataclass(frozen=True)
class Verdict:
    kind: str
    reason: str


def _time(raw) -> datetime | None:
    try:
        t = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _is_zero(v) -> bool:
    try:
        return v is not None and str(v).strip() != "" and float(v) == 0
    except (TypeError, ValueError):
        return False


def classify(meta: dict, reject_calls: list[str] | None, any_calls: bool) -> Verdict:
    """The verdict for one Passed row. reject_calls: created_at of the job's JEV reject calls."""
    history = [h for h in (meta.get("status_history") or []) if isinstance(h, dict)]
    into = [h for h in history if h.get("to") == PASSED]
    if into and into[-1].get("by"):
        by = into[-1]["by"]
        if by in SCORER_BY:
            return Verdict(MOVE, f"status_history says by={by}")
        return Verdict(KEEP, f"status_history says by={by}")

    import_set_it = bool(meta.get("fit_224712_file")) and (
        _is_zero(meta.get("fit_224712_score")) or _is_zero(meta.get("anzsco_224712_score")))
    if not import_set_it:
        if str(meta.get("jev_decision") or "").lower() == "reject":
            return Verdict(AMBIGUOUS, "JEV said reject, but no record that the import set Passed")
        return Verdict(KEEP, "no score-0 import on record: your own pass")

    if not history:
        return Verdict(AMBIGUOUS, "score 0 on record, but no status_history to date the move")
    if len(into) != 1 or any(h.get("from") == PASSED for h in history):
        return Verdict(AMBIGUOUS, f"moved into Passed {len(into)} time(s) or out of it: a person was involved")
    entry = into[0]
    if entry.get("from") not in IMPORT_FROM:
        return Verdict(AMBIGUOUS, f"moved to Passed from {entry.get('from')!r}, which an import does not move")
    at = _time(entry.get("at"))
    if at is None:
        return Verdict(AMBIGUOUS, "the move into Passed has no readable time")
    if not any_calls:
        return Verdict(LEGACY, "score 0 import, scored before jev_calls existed: no call time to match")
    for raw in reject_calls or []:
        call = _time(raw)
        if call is not None and call - WINDOW_BEFORE <= at <= call + WINDOW_AFTER:
            return Verdict(MOVE, f"Passed at {entry['at']}, JEV reject call at {raw}")
    return Verdict(AMBIGUOUS, "the job has JEV calls, but no reject call within 24 h before the move")


def _calls(conn: sqlite3.Connection) -> tuple[dict, set]:
    """(reject call times by job, jobs with any call). Empty when the table is missing."""
    try:
        rows = conn.execute("SELECT base_url, ref_id, decision, created_at, error_category FROM jev_calls"
                            " WHERE call_kind != 'canary'").fetchall()
    except sqlite3.OperationalError:
        return {}, set()
    rejects: dict[tuple[str, str], list[str]] = {}
    seen: set[tuple[str, str]] = set()
    for base_url, ref_id, decision, created_at, err in rows:
        for key in ((base_url or "", str(ref_id)), ("", str(ref_id))):
            seen.add(key)
            if decision == "reject" and not err:
                rejects.setdefault(key, []).append(created_at)
    return rejects, seen


def scan(conn: sqlite3.Connection) -> list[dict]:
    rejects, seen = _calls(conn)
    out = []
    for base_url, ref_id, title, company, raw in conn.execute(
            "SELECT base_url, ref_id, title, company, metadata_json FROM jobs WHERE status = ?", (PASSED,)):
        try:
            meta = json.loads(raw or "{}") or {}
        except json.JSONDecodeError:
            meta = {}
        key = (base_url or "", str(ref_id))
        times = rejects.get(key) or rejects.get(("", str(ref_id)))
        verdict = classify(meta, times, key in seen or ("", str(ref_id)) in seen)
        out.append({"base_url": base_url, "ref_id": ref_id, "title": title or "", "company": company or "",
                    "verdict": verdict.kind, "reason": verdict.reason})
    return out


def _backup(db_path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = db_path.with_suffix(f".sqlite.bak_{stamp}")
    n = 1
    while backup.exists():
        backup = db_path.with_suffix(f".sqlite.bak_{stamp}_{n}")
        n += 1
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(backup))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return backup


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Move JEV-set Passed rows to Skip. Dry-run by default.")
    p.add_argument("--db", help="Database file. Default: JOB_DB_PATH from .env, else database/jobs.sqlite.")
    p.add_argument("--apply", action="store_true", help="Back up the database, then move the rows.")
    p.add_argument("--include-legacy", action="store_true",
                   help="Also move score-0 rows scored before jev_calls existed (see the module docstring).")
    p.add_argument("--report", help="Write every Passed row with its verdict and reason to this CSV.")
    args = p.parse_args(argv)

    if not args.db:
        job_db.load_local_env()
    db_path = job_db.resolve_db_path(args.db)
    if not db_path.exists():
        print(f"DB not found: {db_path}")
        return 1

    ro = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        rows = scan(ro)
    finally:
        ro.close()
    moving = {MOVE, LEGACY} if args.include_legacy else {MOVE}
    todo = [r for r in rows if r["verdict"] in moving]
    counts = {k: sum(r["verdict"] == k for r in rows) for k in (MOVE, LEGACY, AMBIGUOUS, KEEP)}
    print(f"Database: {db_path}")
    print(f"Passed rows: {len(rows)}. move={counts[MOVE]} legacy={counts[LEGACY]} "
          f"ambiguous={counts[AMBIGUOUS]} keep={counts[KEEP]}")
    for kind in (MOVE, LEGACY, AMBIGUOUS):
        for r in (r for r in rows if r["verdict"] == kind):
            print(f"[{kind}] {r['ref_id']}  {r['company'][:30]} | {r['title'][:50]}  ({r['reason']})")
    if args.report:
        with open(args.report, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["base_url", "ref_id", "title", "company", "verdict", "reason"])
            w.writeheader()
            w.writerows(rows)
        print(f"Report written: {args.report}")
    unchanged = "legacy and ambiguous" if not args.include_legacy else "ambiguous"
    if not args.apply:
        print(f"Dry-run. Nothing written. Re-run with --apply to move {len(todo)} row(s) to Skip. "
              f"The {unchanged} rows stay Passed.")
        return 0
    if not todo:
        print("Nothing to move.")
        return 0

    print(f"Backup written: {_backup(db_path)}")
    moved = conflicts = 0
    with job_db.JobDB(db_path) as db:
        for r in todo:
            try:
                db.set_status(r["base_url"], r["ref_id"], SKIP, force=True, expected=PASSED, by=job_db.BY_SYSTEM)
                moved += 1
            except (job_db.StatusConflictError, KeyError):
                conflicts += 1
    print(f"Applied. Moved to Skip: {moved}. Changed since the scan, left alone: {conflicts}. "
          f"The {unchanged} rows stay Passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
