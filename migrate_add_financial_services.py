#!/usr/bin/env python3
"""
Add the nullable jobs.is_financial_services column (1 = true, 0 = false, NULL = unknown).

Backfills 1 for companies on database/banks_sydney.json. Every other row stays NULL
until the scorer sets it. Safe to run twice: the column is added only once.
Creates a backup before any write.

Usage:
  python migrate_add_financial_services.py                  # dry-run (shows counts)
  python migrate_add_financial_services.py --apply          # write changes
  python migrate_add_financial_services.py --apply --db path/to/jobs.sqlite
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

import jev_rubric

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "database" / "jobs.sqlite"
COLUMN = "is_financial_services"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=str(DEFAULT_DB))
    p.add_argument("--apply", action="store_true", help="Write changes. Default is dry-run.")
    args = p.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"DB not found: {db_path}")
        return 1

    conn = sqlite3.connect(str(db_path))
    cols = {row[1] for row in conn.execute("PRAGMA table_info(jobs)")}
    has_column = COLUMN in cols
    banks = jev_rubric.load_bank_names(ROOT / "database" / "banks_sydney.json")
    rows = conn.execute("SELECT base_url, ref_id, company FROM jobs").fetchall()
    hits = [(b, r) for b, r, c in rows if jev_rubric.roster_match(c or "", banks)]
    print(f"Rows scanned: {len(rows)}. Column present: {has_column}. Roster matches: {len(hits)}.")

    if not args.apply:
        print("Dry-run. Re-run with --apply to add the column and backfill roster matches.")
        conn.close()
        return 0

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = db_path.with_suffix(f".sqlite.bak_{stamp}")
    n = 1
    while backup.exists():
        backup = db_path.with_suffix(f".sqlite.bak_{stamp}_{n}")
        n += 1
    conn.close()
    shutil.copy2(db_path, backup)
    print(f"Backup written: {backup}")

    conn = sqlite3.connect(str(db_path))
    if not has_column:
        conn.execute(f"ALTER TABLE jobs ADD COLUMN {COLUMN} INTEGER CHECK ({COLUMN} IN (0, 1))")
    before = conn.total_changes
    conn.executemany(
        f"UPDATE jobs SET {COLUMN} = 1 WHERE base_url = ? AND ref_id = ? AND {COLUMN} IS NULL", hits
    )
    changed = conn.total_changes - before
    conn.commit()
    print(f"Applied. Column {'added' if not has_column else 'kept'}. Roster rows set to 1: {changed}.")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
