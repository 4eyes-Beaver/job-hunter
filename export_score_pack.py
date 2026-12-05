#!/usr/bin/env python3
"""
Build a compact JSON pack for the Chat scoring prompt.

This writes only the fields the prompt needs. The JD is the full text from the database.
Use --desc-chars to cut it for a Chat paste.

Usage:
  python export_score_pack.py
  python export_score_pack.py --status New --out score_pack.json
  python export_score_pack.py --limit 25 --desc-chars 4000
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

DEFAULT_DB = "database/jobs.sqlite"
DEFAULT_OUT = "score_pack.json"
DESC_CHARS = 0


def _meta(raw: str) -> dict:
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}


def build_pack(db_path: str, status: str | None, limit: int, desc_chars: int) -> list[dict]:
    path = Path(db_path)
    if not path.exists():
        raise SystemExit(f"Database not found: {path.resolve()}")

    sql = "SELECT * FROM jobs"
    args: list = []
    if status:
        sql += " WHERE status = ?"
        args.append(status)
    sql += " ORDER BY first_seen_at DESC"
    if limit and limit > 0:
        sql += " LIMIT ?"
        args.append(int(limit))

    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, args).fetchall()

    pack = []
    for r in rows:
        meta = _meta(r["metadata_json"])
        desc = r["description"] or ""
        truncated = 0 < desc_chars < len(desc)
        pack.append(
            {
                "ref_id": r["ref_id"],
                "source": r["source"],
                "cluster": r["cluster"],
                "title": r["title"],
                "company": r["company"],
                "location": r["location"],
                "link": r["link"],
                "keyword": meta.get("keyword"),
                "lane": meta.get("lane"),
                "employment_type": meta.get("employment_type") or meta.get("employmentType"),
                "position_type": meta.get("position_type") or meta.get("positionType"),
                "posted_at": meta.get("posted_at") or meta.get("postedDate"),
                "salary": meta.get("salary") or meta.get("salary_raw"),
                "minSalary": meta.get("minSalary"),
                "maxSalary": meta.get("maxSalary"),
                "description": desc[:desc_chars] if truncated else desc,
                "description_truncated": truncated,
            }
        )
    return pack


def main() -> None:
    p = argparse.ArgumentParser(description="Export a compact score pack for Chat LLM")
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument("--out", default=DEFAULT_OUT)
    p.add_argument("--status", default="New", help="Row status to include. Empty string = all.")
    p.add_argument("--limit", type=int, default=0, help="Max rows. 0 = all matching.")
    p.add_argument("--desc-chars", type=int, default=DESC_CHARS, help="Cut the JD to N characters. 0 = full text.")
    args = p.parse_args()

    status = args.status if args.status != "" else None
    pack = build_pack(args.db, status, args.limit, args.desc_chars)
    out = Path(args.out)
    out.write_text(json.dumps(pack, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(pack)} jobs to {out.resolve()}")
    print("Paste score_prompt.md into Chat, then paste this file (or a slice of it).")


if __name__ == "__main__":
    main()
