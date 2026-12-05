#!/usr/bin/env python3
"""
Add the jd_fetch table (attempts, last attempt time, last error, state for each ad saved with no description).

Opening a database with JobDB creates the table by itself, so this script is optional. Use it to see what the
re-fetch will do before the first scrape: the dry run counts the ads with no usable description by board and day.
Nothing is backfilled: an ad with no description is found from the jobs table, and the table only holds attempts.
Safe to run twice. Creates a backup before any write.

Usage:
  python migrate_add_jd_fetch.py                  # dry-run (shows counts)
  python migrate_add_jd_fetch.py --apply          # create the table
  python migrate_add_jd_fetch.py --apply --db path/to/jobs.sqlite
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from job_db import MIN_JD_CHARS, JobDB, jd_summary

ROOT = Path(__file__).resolve().parent
DEFAULT_DB = ROOT / "database" / "jobs.sqlite"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=str(DEFAULT_DB))
    p.add_argument("--apply", action="store_true", help="Write changes. Default is dry-run.")
    args = p.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"DB not found: {db_path}")
        return 1

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    has_table = bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'jd_fetch'").fetchone())
    rows = conn.execute(
        "SELECT source, substr(first_seen_at, 1, 10), COUNT(*) FROM jobs WHERE length(trim(COALESCE(description, ''))) < ? "
        "GROUP BY 1, 2 ORDER BY 2, 1", (MIN_JD_CHARS,)).fetchall()
    print(f"jd_fetch table present: {has_table}. Ads under {MIN_JD_CHARS} characters: {sum(r[2] for r in rows)}.")
    for source, day, n in rows:
        print(f"  {day}  {source or '?':20} {n}")
    print(f"Summary: {jd_summary(conn)}")
    conn.close()

    if not args.apply:
        print("Dry-run. Re-run with --apply to create the table. Then: python job_scraper.py --refetch-missing-jd")
        return 0

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = db_path.with_suffix(f".sqlite.bak_{stamp}")
    n = 1
    while backup.exists():
        backup = db_path.with_suffix(f".sqlite.bak_{stamp}_{n}")
        n += 1
    shutil.copy2(db_path, backup)
    print(f"Backup written: {backup}")
    JobDB(db_path).close()
    print("Applied. The jd_fetch table exists.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
