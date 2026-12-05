#!/usr/bin/env python3
"""
Manually set jobs.status in jobs.sqlite.

Match is by ref_id (usually unique). If the same id exists on more than
one board, pass --cluster / "source" to pin it.

Examples:
  python update_status.py --ref-id 4428932217 --status Reviewed
  python update_status.py --ref-id 4428932217,94599919,24790724 --status Reviewed
  python update_status.py '{"ref_id":"4428932217,94599919","status":"Reviewed"}'
  python update_status.py updates.json
  python update_status.py --ref-id 4428932217 --status Reviewed --cluster linkedin
  python update_status.py --list-status Reviewed
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from job_db import BY_USER, JobDB, ProtectedStatusError, normalize_status

DEFAULT_DB = "database/jobs.sqlite"


def split_ref_ids(raw: str | None) -> list[str]:
    """Comma-separated ref_ids. Whitespace around commas is ignored."""
    if not raw:
        return []
    seen: set[str] = set()
    out: list[str] = []
    for part in str(raw).split(","):
        rid = part.strip()
        if not rid or rid in seen:
            continue
        seen.add(rid)
        out.append(rid)
    return out


def load_updates(raw_args: list[str]) -> list[dict]:
    updates: list[dict] = []
    for raw in raw_args:
        path = Path(raw)
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            payload = json.loads(text)
        else:
            payload = json.loads(raw)
        if isinstance(payload, dict) and "results" in payload:
            payload = payload["results"]
        if isinstance(payload, dict):
            updates.append(payload)
        elif isinstance(payload, list):
            updates.extend(payload)
        else:
            raise ValueError(f"Unsupported payload: {type(payload)}")
    return updates


def apply_one(db: JobDB, ref_id: str, status: str, cluster: str | None, force: bool = False) -> int:
    matches = db.find_by_ref_id(ref_id, cluster=cluster)
    exact = [m for m in matches if str(m.get("ref_id")) == str(ref_id)]
    rows = exact or matches
    if not rows:
        print(f"[miss] ref_id={ref_id} cluster={cluster or '*'}")
        return 0
    if len(rows) > 1 and not cluster:
        print(f"[ambiguous] ref_id={ref_id} matches {len(rows)} rows; pass --cluster")
        for r in rows:
            print(
                f"         {r['cluster']:18} {r['ref_id']}  "
                f"{r['status']:12}  {r.get('company','')}  {r.get('title','')}"
            )
        return 0
    n = 0
    for r in rows:
        old = r.get("status")
        try:
            status = normalize_status(status)
            db.set_status(r["base_url"], r["ref_id"], status, force=force, by=BY_USER)
        except ProtectedStatusError as e:
            print(f"[locked] {r['cluster']:18} {r['ref_id']}  {e}")
            continue
        n += 1
        print(
            f"[ok] {r['cluster']:18} {r['ref_id']}  "
            f"{old} -> {status}  | {r.get('company','')} — {r.get('title','')}"
        )
    return n


def main() -> int:
    p = argparse.ArgumentParser(description="Update jobs.status by ref_id")
    p.add_argument("payload", nargs="*", help="JSON object/array or path to .json")
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument(
        "--ref-id",
        dest="ref_id",
        help="One ref_id, or several separated by commas",
    )
    p.add_argument("--status")
    p.add_argument("--cluster", help="linkedin | seek | efinancialcareers")
    p.add_argument("--list-status", help="Print rows with this status and exit")
    p.add_argument(
        "--force",
        action="store_true",
        help="Allow changing Reviewed / Passed / Applied / Interview",
    )
    args = p.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        print(f"DB not found: {db_path.resolve()}", file=sys.stderr)
        return 1

    with JobDB(db_path) as db:
        if args.list_status:
            listed = normalize_status(args.list_status)
            rows = db.list_jobs(status=listed)
            print(f"{len(rows)} row(s) with status={listed!r}")
            for r in rows:
                print(
                    f"  {r['cluster']:18} {r['ref_id']:14} "
                    f"{r.get('company','')} — {r.get('title','')}"
                )
            return 0

        updates: list[dict] = []
        if args.ref_id and args.status:
            for rid in split_ref_ids(args.ref_id):
                updates.append(
                    {
                        "ref_id": rid,
                        "status": args.status,
                        "cluster": args.cluster,
                    }
                )
        if args.payload:
            updates.extend(load_updates(args.payload))

        if not updates:
            p.print_help()
            return 2

        ok = 0
        miss = 0
        for u in updates:
            raw_id = u.get("ref_id") or u.get("id") or ""
            status = str(u.get("status") or "").strip()
            cluster = u.get("cluster") or u.get("source") or args.cluster
            if cluster:
                cluster = str(cluster).strip()
            ids = split_ref_ids(raw_id)
            if not ids or not status:
                print(f"[skip] need ref_id and status: {u}")
                miss += 1
                continue
            for ref_id in ids:
                n = apply_one(db, ref_id, status, cluster, force=args.force)
                if n:
                    ok += n
                else:
                    miss += 1
        print(f"updated={ok} missed={miss}")
        return 0 if miss == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
