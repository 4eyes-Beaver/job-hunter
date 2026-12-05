"""Put a run's JEV scores back into jobs.sqlite without calling JEV again. Dry run unless --apply.

    python pipeline.py recover-scores --run 20261025_035606_0067
    python pipeline.py recover-scores --run 20261025_035606_0067 --from-db "<old jobs.sqlite>"
    python pipeline.py recover-scores --run 20261025_035606_0067 --from-db "<old jobs.sqlite>" --apply

Sources, in this order:
  1. --from-db: a jobs.sqlite that still holds the run (for example a copy made before the file was replaced).
     Read only. Its rows the target lacks are added: jobs, pipeline_runs, jev_calls, run_checks, job_flags,
     run_events. Nothing in the target is overwritten.
  2. The run's fit CSVs (exports/packs/CSV/OLD_CSV/run_<id>_s*_fit_anzsco.csv), imported with the scorer's own
     import (jev_scorer.import_fit_csvs): the same status moves and lock rules as the run itself.
     Without the CSVs, the rows are rebuilt from exports/packs/STATS/run_<id>_*.json.

Safe to repeat: inserts skip rows that exist and a second import reports "same". --apply first writes a
backup next to the database. The dry run does every step on a temporary copy and prints what would change.
"""
from __future__ import annotations

import csv
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from job_db import connect_uri, sqlite_uri

ROOT = Path(__file__).resolve().parent
CSV_DIRS = (ROOT / "exports" / "packs" / "CSV" / "OLD_CSV", ROOT / "exports" / "packs" / "CSV")
STATS_DIR = ROOT / "exports" / "packs" / "STATS"
HISTORY = ("pipeline_runs", "run_checks", "job_flags")
CSV_FIELDS = ("ref_id", "company", "title", "ANZSCO_224712_SCORE", "FIT_SCORE", "JEV_DECISION", "JEV_FAMILY",
              "IS_FINANCIAL_SERVICES", "financial_services_source", "jev_model")


def _copy_db(src: Path, dst: Path) -> None:
    """A consistent copy, WAL included (the sqlite backup API, not a file copy)."""
    a = connect_uri(src, read_only=True)
    b = sqlite3.connect(str(dst))
    try:
        a.backup(b)
    finally:
        a.close()
        b.close()


def _ensure_schemas(db: Path) -> None:
    import jev_calls
    import orchestrator
    import run_health
    import run_log
    conn = sqlite3.connect(str(db))
    try:
        conn.executescript(orchestrator.SCHEMA)
        jev_calls.ensure(conn)
        conn.executescript(run_health.SCHEMA)
        run_log.ensure(conn)
        conn.commit()
    finally:
        conn.close()


def _cols(conn: sqlite3.Connection, schema: str, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA {schema}.table_info({table})")]


def _status_counts(conn: sqlite3.Connection) -> dict[str, int]:
    return {s: n for s, n in conn.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status ORDER BY status")}


def copy_history(db: Path, from_db: Path) -> dict[str, int]:
    """Add the rows of from_db that db lacks. Never updates or deletes a row in db."""
    conn = connect_uri(db)
    added: dict[str, int] = {}
    try:
        conn.execute("ATTACH DATABASE ? AS src", (sqlite_uri(from_db, read_only=True),))
        src_tables = {r[0] for r in conn.execute("SELECT name FROM src.sqlite_master WHERE type='table'")}
        with conn:
            for table in ("jobs",) + HISTORY:
                if table not in src_tables:
                    continue
                cols = [c for c in _cols(conn, "main", table) if c in set(_cols(conn, "src", table))]
                names = ", ".join(f'"{c}"' for c in cols)
                before = conn.total_changes
                conn.execute(f"INSERT OR IGNORE INTO main.{table} ({names}) SELECT {names} FROM src.{table}")
                added[table] = conn.total_changes - before
            for table in ("jev_calls", "run_events"):
                if table not in src_tables:
                    continue
                cols = [c for c in _cols(conn, "main", table) if c != "id" and c in set(_cols(conn, "src", table))]
                names = ", ".join(f'"{c}"' for c in cols)
                before = conn.total_changes
                conn.execute(f"INSERT INTO main.{table} ({names}) SELECT {names} FROM src.{table} s "
                             f"WHERE s.run_id NOT IN (SELECT DISTINCT run_id FROM main.{table}) ORDER BY s.id")
                added[table] = conn.total_changes - before
    finally:
        conn.close()
    return added


def score_files(run_id: str, workdir: Path) -> tuple[list[Path], str]:
    """The run's fit CSVs, or CSVs rebuilt from its stats files. Returns (paths, where they came from)."""
    seen: dict[str, Path] = {}
    for d in CSV_DIRS:
        for p in sorted(d.glob(f"run_{run_id}_s*_fit_anzsco.csv")):
            seen.setdefault(p.name, p)
    if seen:
        return [seen[k] for k in sorted(seen)], "fit CSVs"
    import json
    out = []
    for st in sorted(STATS_DIR.glob(f"run_{run_id}_s*.json")):
        data = json.loads(st.read_text(encoding="utf-8"))
        path = workdir / f"{st.stem}_fit_anzsco.csv"
        with path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
            w.writeheader()
            for job in data.get("jobs") or []:
                if job.get("error_category"):
                    continue
                w.writerow({k: job.get(k, "") for k in CSV_FIELDS})
        out.append(path)
    return out, "stats files" if out else "nothing"


def status_differences(db: Path, from_db: Path, limit: int = 20) -> list[tuple]:
    conn = connect_uri(db)
    try:
        conn.execute("ATTACH DATABASE ? AS src", (sqlite_uri(from_db, read_only=True),))
        return conn.execute(
            "SELECT m.ref_id, m.title, m.company, s.status, m.status FROM main.jobs m JOIN src.jobs s "
            "ON s.base_url = m.base_url AND s.ref_id = m.ref_id WHERE s.status != m.status ORDER BY m.status, m.ref_id LIMIT ?",
            (limit,)).fetchall()
    finally:
        conn.close()


def recover(db: Path, run_id: str, from_db: Path | None, apply: bool) -> dict:
    """Returns the report. With apply=False the work happens on a temporary copy that is then deleted."""
    db = Path(db).expanduser().resolve()
    if not db.is_file():
        raise SystemExit(f"No database at {db}")
    if from_db is not None:
        given = from_db
        from_db = Path(from_db).expanduser().resolve()
        if not from_db.is_file():
            raise SystemExit(f"--from-db {given}: no file at {from_db} (relative paths start from {Path.cwd()})")
        if os.path.samefile(from_db, db):
            raise SystemExit(f"--from-db {from_db} is the database being repaired (JOB_DB_PATH). "
                             "Point it at the other copy.")
    tmp = Path(tempfile.mkdtemp(prefix="recover_"))
    try:
        if apply:
            backup = db.with_name(f"{db.name}.bak_before_recover_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
            _copy_db(db, backup)
            work = db
        else:
            backup = None
            work = tmp / "jobs.sqlite"
            _copy_db(db, work)
        _ensure_schemas(work)
        conn = sqlite3.connect(str(work))
        before = _status_counts(conn)
        conn.close()
        added = copy_history(work, from_db) if from_db else {}
        paths, source = score_files(run_id, tmp)
        imported = {}
        if paths:
            import jev_scorer
            old = os.environ.get("JOB_DB_PATH")
            os.environ["JOB_DB_PATH"] = str(work)
            try:
                imported = jev_scorer.import_fit_csvs(paths)["counts"]
            finally:
                if old is None:
                    os.environ.pop("JOB_DB_PATH", None)
                else:
                    os.environ["JOB_DB_PATH"] = old
        conn = sqlite3.connect(str(work))
        after = _status_counts(conn)
        landed = conn.execute("SELECT COUNT(*) FROM jobs WHERE json_extract(metadata_json, '$.fit_224712_file') LIKE ?",
                              (f"run_{run_id}_%",)).fetchone()[0]
        conn.close()
        import run_health
        check_conn = run_health.connect(work)
        try:
            check = run_health.scores_in_register(check_conn, run_id)
            if apply:
                with check_conn:
                    check_conn.execute('DELETE FROM run_checks WHERE run_id = ? AND "check" = ?', (run_id, check.check))
                    check_conn.execute('INSERT INTO run_checks (run_id, "check", severity, value, observed, threshold, detail, created_at) '
                                       "VALUES (?,?,?,?,?,?,?,?)", (run_id, check.check, check.severity, check.value, check.observed,
                                                                   check.threshold, check.detail, datetime.now().isoformat()))
        finally:
            check_conn.close()
        diffs = status_differences(work, from_db) if from_db else []
        return {"db": str(db), "backup": str(backup) if backup else None, "applied": apply, "added": added,
                "score_source": source, "score_files": [p.name for p in paths], "imported": imported,
                "before": before, "after": after, "rows_with_run_scores": landed, "check": check, "status_differences": diffs}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def print_report(r: dict) -> None:
    print(("APPLIED to " if r["applied"] else "DRY RUN on a copy of ") + r["db"])
    if r["backup"]:
        print(f"Backup first: {r['backup']}")
    if r["added"]:
        print("Rows added from --from-db (existing rows untouched): " + ", ".join(f"{k} {v}" for k, v in r["added"].items()))
    print(f"Scores from {r['score_source']}: {len(r['score_files'])} file(s)")
    if r["imported"]:
        print(f"Import: {r['imported']}")
    keys = sorted(set(r["before"]) | set(r["after"]))
    print(f"{'status':<26}{'before':>8}{'after':>8}")
    for k in keys:
        b, a = r["before"].get(k, 0), r["after"].get(k, 0)
        print(f"{k:<26}{b:>8}{a:>8}" + (f"  ({a - b:+d})" if a != b else ""))
    print(f"Jobs holding this run's scores: {r['rows_with_run_scores']}")
    c = r["check"]
    print(f"Check scores_in_register: {c.severity.upper()}  {c.detail}")
    if r["status_differences"]:
        print("Statuses that still differ from --from-db (not changed by recovery; review them in the register):")
        for ref, title, company, old, new in r["status_differences"]:
            print(f"  {ref}  {old} in --from-db, {new} now  {title} @ {company}")
    if not r["applied"]:
        print("Nothing was written. Rerun with --apply to write.")
