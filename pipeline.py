#!/usr/bin/env python3
"""
One process around jobs.sqlite.

  python pipeline.py stats
  python pipeline.py pack
  python pipeline.py import scores.json
  python pipeline.py status --ref-id 4454401364 --status Reviewed
  python pipeline.py export
  python pipeline.py reset-scores
  python pipeline.py scrape --week methods
  python pipeline.py dedupe
  python pipeline.py dedupe --apply
  python pipeline.py run-all
  python pipeline.py runs

Existing scripts stay as thin engines. This file is the operator entry point.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from job_db import (
    CANONICAL_STATUSES,
    JobDB,
    ProtectedStatusError,
    load_local_env,
    normalize_status,
    resolve_db_path,
    is_repost_window,
    listing_posted_at,
    soft_fingerprint,
)

ROOT = Path(__file__).resolve().parent
EXPORTS = ROOT / "exports"
PACK_DIR = EXPORTS / "packs"
SCORE_DIR = EXPORTS / "scores"
CSV_DIR = EXPORTS / "csv"
SNAP_DIR = EXPORTS / "snapshots"
LOG_DIR = ROOT / "logs"
SLICE = 100


def _ensure_dirs() -> None:
    for d in (EXPORTS, PACK_DIR, SCORE_DIR, CSV_DIR, SNAP_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def _open_db(path: str | None) -> JobDB:
    return JobDB(resolve_db_path(path))


def _pack_row(row: dict) -> dict:
    meta = row.get("metadata") or {}
    desc = row.get("description") or ""
    return {
        "ref_id": row.get("ref_id"),
        "source": row.get("source"),
        "cluster": row.get("cluster"),
        "title": row.get("title"),
        "company": row.get("company"),
        "location": row.get("location"),
        "link": row.get("link"),
        "keyword": meta.get("keyword"),
        "lane": meta.get("lane"),
        "employment_type": meta.get("employment_type") or meta.get("employmentType"),
        "position_type": meta.get("position_type") or meta.get("positionType"),
        "posted_at": meta.get("posted_at") or meta.get("postedDate"),
        "salary": meta.get("salary") or meta.get("salary_raw"),
        "minSalary": meta.get("minSalary"),
        "maxSalary": meta.get("maxSalary"),
        "description": desc,
    }


def cmd_stats(args: argparse.Namespace) -> int:
    db = _open_db(args.db)
    print(f"DB {db.path.resolve()}  rows={db.count_jobs()}")
    print("status ", db.status_counts())
    print("cluster", db.cluster_counts())
    print("lane   ", db.lane_counts())
    print("keyword", db.keyword_counts())
    db.close()
    return 0


def cmd_auto_score(args: argparse.Namespace) -> int:
    """run-all without the scrape step: pack --statuses (default New/Apply/Watch), score, import, archive."""
    args.categories = ""
    return cmd_run_all(args)


def cmd_run_all(args: argparse.Namespace) -> int:
    import orchestrator

    run = orchestrator.start(orchestrator.options_from_args(args), resume_id=args.resume)
    return 0 if run.state == "done" else 1


def cmd_recover_scores(args: argparse.Namespace) -> int:
    import recover_scores

    report = recover_scores.recover(resolve_db_path(args.db), args.run, Path(args.from_db) if args.from_db else None, args.apply)
    recover_scores.print_report(report)
    return 0 if report["check"].severity != "fail" else 1


def cmd_runs(args: argparse.Namespace) -> int:
    import orchestrator

    store = orchestrator.RunStore(args.db)
    try:
        for run in store.latest(args.n):
            print(json.dumps(run.__dict__, indent=2))
    finally:
        store.close()
    return 0


def cmd_pack(args: argparse.Namespace) -> int:
    _ensure_dirs()
    db = _open_db(args.db)
    status = None if args.status == "" else normalize_status(args.status)
    rows = db.query_jobs(status=status)
    db.close()
    pack = [_pack_row(r) for r in rows]
    cap = args.limit if args.limit and args.limit > 0 else SLICE
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    if not pack:
        print(f"No rows with status={status}. Nothing written.")
        return 0
    slices = []
    for i in range(0, len(pack), cap):
        chunk = pack[i : i + cap]
        n = i // cap + 1
        name = f"score_pack_{stamp}_s{n}_n{len(chunk)}.json"
        path = PACK_DIR / name
        path.write_text(json.dumps(chunk, indent=2, ensure_ascii=False), encoding="utf-8")
        slices.append({"file": str(path.relative_to(ROOT)), "count": len(chunk)})
        print(f"Wrote {len(chunk)} jobs -> {path}")
    manifest = {
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "status_filter": status,
        "slice_size": cap,
        "total": len(pack),
        "slices": slices,
        "prompt": "score_prompt.md",
        "paste_scores_as": "exports/scores/scores.json or scores.json",
    }
    (PACK_DIR / "latest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Total {len(pack)} in {len(slices)} slice(s). Paste score_prompt.md then slice 1.")
    return 0


def _run(script: str, extra: list[str]) -> int:
    cmd = [sys.executable, str(ROOT / script), *extra]
    print("+", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(ROOT))


def cmd_import(args: argparse.Namespace) -> int:
    scores = Path(args.scores)
    if not scores.exists():
        alt = SCORE_DIR / scores.name
        if alt.exists():
            scores = alt
        else:
            print(f"Score file not found: {scores} (also looked in {SCORE_DIR})", file=sys.stderr)
            return 1
    extra = [str(scores), "--db", str(resolve_db_path(args.db))]
    if args.apply_status:
        extra.append("--apply-status")
    return _run("import_scores.py", extra)


def cmd_reset(args: argparse.Namespace) -> int:
    extra = ["--reset", "--db", str(resolve_db_path(args.db))]
    return _run("import_scores.py", extra)


def cmd_export(args: argparse.Namespace) -> int:
    _ensure_dirs()
    out = Path(args.out) if args.out else CSV_DIR / "job.csv"
    extra = ["--db", str(resolve_db_path(args.db)), "--out", str(out)]
    if args.no_filter:
        extra.append("--no-filter")
    else:
        extra.extend(["--days", str(args.days), "--salary-min", str(args.salary_min)])
        if args.salary_max:
            extra.extend(["--salary-max", str(args.salary_max)])
        if args.strict_salary:
            extra.append("--strict-salary")
        if args.allow_contract:
            extra.append("--allow-contract")
    return _run("export_jobs.py", extra)


def cmd_status(args: argparse.Namespace) -> int:
    extra: list[str] = ["--db", str(resolve_db_path(args.db))]
    if args.list_status:
        extra.extend(["--list-status", args.list_status])
        return _run("update_status.py", extra)
    if args.ref_id and args.status:
        extra.extend(["--ref-id", args.ref_id, "--status", args.status])
        if args.cluster:
            extra.extend(["--cluster", args.cluster])
        if args.force:
            extra.append("--force")
        return _run("update_status.py", extra)
    print("Need --ref-id and --status, or --list-status", file=sys.stderr)
    return 2


KEEP_RANK = {
    "Applied": 80,
    "Interview": 75,
    "Rejected": 70,
    "Passed": 60,
    "Pending Review": 50,
    "Apply": 40,
    "Watch": 30,
    "Skip": 20,
    "New": 10,
}


def _keep_row(group: list[dict]) -> dict:
    """Prefer a judged row; if all New, keep the oldest first_seen."""
    return max(
        group,
        key=lambda r: (
            KEEP_RANK.get(r.get("status") or "", 0),
            len(r.get("description") or ""),
            "-" + str(r.get("first_seen_at") or ""),
        ),
    )


def cmd_dedupe(args: argparse.Namespace) -> int:
    """
    Collapse existing soft-dupes (title + employer + JD[:200]).
    Default is dry-run. Pass --apply to delete.
    Only New siblings are removed. Locked rows are never deleted.
    """
    db = _open_db(args.db)
    groups: dict[str, list[dict]] = {}
    for row in db.list_jobs():
        key = soft_fingerprint(row.get("title"), row.get("company"), row.get("description"))
        if key == "\n\n":
            continue
        groups.setdefault(key, []).append(row)
    colliding: list[list[dict]] = []
    for group in groups.values():
        if len(group) < 2:
            continue
        buckets: list[list[dict]] = []
        for row in group:
            dt = listing_posted_at(row)
            placed = False
            for bucket in buckets:
                if any(not is_repost_window(dt, listing_posted_at(other)) for other in bucket):
                    bucket.append(row)
                    placed = True
                    break
            if not placed:
                buckets.append([row])
        colliding.extend(b for b in buckets if len(b) > 1)
    drop_n = 0
    keep_n = 0
    for group in colliding:
        keep = _keep_row(group)
        keep_n += 1
        print(
            f"KEEP  {keep.get('status')} {keep.get('cluster')} "
            f"{keep.get('ref_id')}  {keep.get('title')} @ {keep.get('company')}"
        )
        for row in group:
            if row["base_url"] == keep["base_url"] and row["ref_id"] == keep["ref_id"]:
                continue
            status = row.get("status")
            if status != "New":
                print(
                    f"  HOLD {status} {row.get('cluster')} {row.get('ref_id')} "
                    f"(not New — left in place)"
                )
                continue
            print(
                f"  DROP New {row.get('cluster')} {row.get('ref_id')} "
                f"{row.get('title')}"
            )
            if args.apply:
                try:
                    db.delete_job(row["base_url"], row["ref_id"])
                    drop_n += 1
                except ProtectedStatusError as e:
                    print(f"  LOCK {e}")
            else:
                drop_n += 1
    db.close()
    mode = "applied" if args.apply else "dry-run"
    print(f"\n{mode}: groups={len(colliding)} keep={keep_n} drop_new={drop_n}")
    if not args.apply and drop_n:
        print("Re-run with: python pipeline.py dedupe --apply")
    return 0


def cmd_flag_cut(args: argparse.Namespace) -> int:
    db = _open_db(args.db)
    n = db.flag_cut_descriptions()
    print(f"flagged {n} new row(s); {len(db.cut_rows())} row(s) are flagged as cut. The next scrape fetches their ads again.")
    db.close()
    return 0


def cmd_refetch(args: argparse.Namespace) -> int:
    """Fetch flagged LinkedIn ads now from the public guest endpoint. Other boards refresh on the next scrape."""
    from job_scraper import linkedin_description, linkedin_job_id

    db = _open_db(args.db)
    db.flag_cut_descriptions()
    rows = db.cut_rows("LinkedIn")
    if args.status:
        rows = [r for r in rows if r.get("status") in args.status]
    counts: dict[str, int] = {}
    for r in rows[: args.limit]:
        job_id = linkedin_job_id(r.get("link") or "")
        result = db.refresh_description(r["base_url"], r["ref_id"], linkedin_description(job_id) if job_id else "")
        counts[result] = counts.get(result, 0) + 1
        print(f"  {result:9} {r['ref_id']} {len(db.get(r['base_url'], r['ref_id'])['description'] or '')} chars  {r['title']}")
    print(f"refetch: {counts or 'nothing flagged'}")
    db.close()
    return 0


def cmd_scrape(args: argparse.Namespace) -> int:
    extra = ["--week", args.week, "--limit", str(args.limit), "--db", str(resolve_db_path(args.db))]
    if getattr(args, "boards", None):
        extra.extend(["--boards", args.boards])
    if getattr(args, "headless", False):
        extra.append("--headless")
    for q in args.query or []:
        extra.extend(["--query", q])
    rc = _run("job_scraper.py", extra)
    refetch = ["--refetch-missing-jd", "--db", str(resolve_db_path(args.db))] + (["--headless"] if getattr(args, "headless", False) else [])
    return rc or _run("job_scraper.py", refetch)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Job pipeline — scrape / pack / import / status / export")
    p.add_argument("--db", default=None, help="Override jobs.sqlite path")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stats", help="Counts by status / board / lane / keyword")

    pk = sub.add_parser("pack", help="Export New jobs as ≤100-row JSON slices")
    pk.add_argument("--status", default="New", help="Status to pack. Empty string = all.")
    pk.add_argument("--limit", type=int, default=SLICE, help="Rows per slice (default 100)")

    im = sub.add_parser("import", help="Write Chat JSON onto metadata (status unchanged unless --apply-status)")
    im.add_argument("scores", help="Path to scores.json")
    im.add_argument("--apply-status", action="store_true", help="Also set Apply/Watch/Skip on unlocked rows")

    sub.add_parser("reset-scores", help="Strip LLM scores on unlocked rows; lock rows are skipped")

    ex = sub.add_parser("export", help="Filtered CSV under exports/csv/")
    ex.add_argument("--out", default=None)
    ex.add_argument("--days", type=int, default=30)
    ex.add_argument("--salary-min", type=int, default=160000)
    ex.add_argument("--salary-max", type=int, default=250000)
    ex.add_argument("--strict-salary", action="store_true")
    ex.add_argument("--allow-contract", action="store_true")
    ex.add_argument("--no-filter", action="store_true")

    st = sub.add_parser("status", help="Human status write (locks respected)")
    st.add_argument("--ref-id")
    st.add_argument("--status")
    st.add_argument("--cluster")
    st.add_argument("--list-status")
    st.add_argument("--force", action="store_true", help="Unlock Passed/Applied/Interview/Pending Review")

    sc = sub.add_parser("scrape", help="Run job_scraper.py (Playwright; out of process)")
    sc.add_argument(
        "--week",
        default="methods",
        choices=["methods", "overflow", "banks", "bank", "A", "B", "C", "a", "b", "c", "224712", "core"],
        help="Search card: methods (default recall net), banks (Sydney employer roster), overflow (short legacy card).",
    )
    sc.add_argument("--boards", default=None, help="Comma list of boards. Default: the scraper's own list (no Glassdoor).")
    sc.add_argument("--query", action="append", default=[])
    sc.add_argument("--limit", type=int, default=50)
    sc.add_argument("--headless", action="store_true")

    dd = sub.add_parser("dedupe", help="Collapse soft-dupes (title+employer+JD[:200]). Dry-run unless --apply")
    dd.add_argument("--apply", action="store_true", help="Delete extra New rows. Default is print-only.")

    ra = sub.add_parser(
        "run-all",
        help="One click: scrape Bank-only, ANZSCO 224712, and AI Enablement in parallel, then pack, score, import, archive",
    )
    ra.add_argument("--categories", default=None, help="Comma list of cards. Default: all three.")
    as_ = sub.add_parser("auto-score", help="Score only, no scrape: pack --statuses (≤100 per slice), run Fit+ANZSCO, import, archive")
    for cmd in (ra, as_):
        cmd.add_argument("--resume", default=None, metavar="RUN_ID", help="Continue a failed run from its failed step")
        cmd.add_argument("--limit", type=int, default=50, help="Cards per query per board")
        cmd.add_argument("--boards", default=None, help="Comma list of boards. Default: the scraper's own list.")
        cmd.add_argument("--max-queries", type=int, default=0, help="First N queries per card only (smoke run)")
        cmd.add_argument("--max-jobs", type=int, default=0, help="Pack and score at most N jobs (cost cap)")
        cmd.add_argument("--parallel", type=int, default=3, help="Cards scraped at once")
        cmd.add_argument("--statuses", default=None,
                         help="Comma list of statuses to pack: New, Apply, Watch. Default: all three.")

    sub.add_parser("flag-cut-descriptions", help="Mark ads cut to 1800 characters by an old pack; the next scrape refetches them")
    rf = sub.add_parser("refetch-descriptions", help="Fetch flagged LinkedIn ads again now (public guest endpoint)")
    rf.add_argument("--limit", type=int, default=20)
    rf.add_argument("--status", action="append", help="Only rows with this status (repeatable)")
    rc = sub.add_parser("recover-scores", help="Put a run's JEV scores back into jobs without calling JEV. Dry run unless --apply")
    rc.add_argument("--run", required=True, metavar="RUN_ID")
    rc.add_argument("--from-db", default=None, help="Old jobs.sqlite that still holds the run (read only)")
    rc.add_argument("--apply", action="store_true", help="Write (after a backup). Default: dry run on a copy")
    rs = sub.add_parser("runs", help="Show recent run-all / auto-score runs")
    rs.add_argument("-n", type=int, default=5)
    return p


def main(argv: list[str] | None = None) -> int:
    load_local_env()
    args = build_parser().parse_args(argv)
    if args.cmd == "stats":
        return cmd_stats(args)
    if args.cmd == "pack":
        return cmd_pack(args)
    if args.cmd == "import":
        return cmd_import(args)
    if args.cmd == "reset-scores":
        return cmd_reset(args)
    if args.cmd == "export":
        return cmd_export(args)
    if args.cmd == "status":
        return cmd_status(args)
    if args.cmd == "scrape":
        return cmd_scrape(args)
    if args.cmd == "dedupe":
        return cmd_dedupe(args)
    if args.cmd == "auto-score":
        return cmd_auto_score(args)
    if args.cmd == "run-all":
        return cmd_run_all(args)
    if args.cmd == "runs":
        return cmd_runs(args)
    if args.cmd == "recover-scores":
        return cmd_recover_scores(args)
    if args.cmd == "flag-cut-descriptions":
        return cmd_flag_cut(args)
    if args.cmd == "refetch-descriptions":
        return cmd_refetch(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
