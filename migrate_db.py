#!/usr/bin/env python3
"""
Stage 1 database cleanup.

Removes the redundant 'pk' key from every metadata_json.
The primary key is already (base_url, ref_id). The 'pk' value is always
base_url + '::' + ref_id and can be reconstructed.

Safe to run on the full 10k-row database.
Creates a backup before any write.

Usage:
  python migrate_db.py                  # dry-run (shows counts)
  python migrate_db.py --apply          # write changes
  python migrate_db.py --apply --db path/to/jobs.sqlite
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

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

    if args.apply:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = db_path.with_suffix(f".sqlite.bak_{stamp}")
        shutil.copy2(db_path, backup)
        print(f"Backup written: {backup}")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    cur.execute("SELECT base_url, ref_id, metadata_json FROM jobs")
    rows = cur.fetchall()
    print(f"Rows scanned: {len(rows)}")

    removed = 0
    unchanged = 0
    for row in rows:
        try:
            meta = json.loads(row["metadata_json"] or "{}")
        except json.JSONDecodeError:
            unchanged += 1
            continue
        if "pk" in meta:
            del meta["pk"]
            removed += 1
            if args.apply:
                new_json = json.dumps(meta, ensure_ascii=False)
                cur.execute(
                    "UPDATE jobs SET metadata_json = ? WHERE base_url = ? AND ref_id = ?",
                    (new_json, row["base_url"], row["ref_id"]),
                )
        else:
            unchanged += 1

    if args.apply:
        conn.commit()
        print(f"Applied. Removed 'pk' from {removed} rows. Unchanged: {unchanged}.")
    else:
        print(f"Dry-run. Would remove 'pk' from {removed} rows. Unchanged: {unchanged}.")
        print("Re-run with --apply to write.")

    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
