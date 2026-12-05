#!/usr/bin/env python3
"""
Map a Chat-LLM score file back onto jobs.sqlite.

Partial replies are fine. A file with 3 scored jobs updates those 3
rows and leaves everything else alone.

Accepts:
  - {"results": [ {...}, ... ]}
  - a bare [ {...}, ... ]
  - markdown fences
  - a chopped tail like: { ... }, { ... } ] }

Match order:
  1. ref_id + source/cluster
  2. ref_id anywhere in link / base_url
  3. exact title + company

[missing] means that listing is not in THIS jobs.sqlite.
Score the pack from `export_score_pack.py` on the same database you import into.

Usage:
  python import_scores.py scores.json
  python import_scores.py scores.json --apply-status
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import sqlite3
from datetime import datetime, timezone

from job_db import JobDB, ProtectedStatusError, is_protected, status_blocks_status_write

DEFAULT_DB = "database/jobs.sqlite"
DEFAULT_SCORES = "database/scores.json"

SCORE_META_KEYS = (
    "score",
    "score_decision",
    "score_reason",
    "score_lane",
    "score_signals",
    "score_source_file",
)


def reset_llm_scores(db_path: str, status: str = "New") -> tuple[int, int]:
    """Works even if local job_db.py has no reset_llm_scores()."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT base_url, ref_id, metadata_json, status FROM jobs").fetchall()
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    n = 0
    for row in rows:
        if status_blocks_status_write(row["status"]) or is_protected(row["status"]):
            continue
        try:
            meta = json.loads(row["metadata_json"] or "{}")
        except json.JSONDecodeError:
            meta = {}
        touched = row["status"] != status
        for key in list(meta.keys()):
            if key in SCORE_META_KEYS or str(key).startswith("score_"):
                meta.pop(key, None)
                touched = True
        if not touched:
            continue
        conn.execute(
            """
            UPDATE jobs
               SET metadata_json = ?, status = ?, last_seen_at = ?
             WHERE base_url = ? AND ref_id = ?
            """,
            (json.dumps(meta, ensure_ascii=False), status, now, row["base_url"], row["ref_id"]),
        )
        n += 1
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    conn.close()
    return n, int(total)

VALID_DECISIONS = {"apply": "Apply", "watch": "Watch", "skip": "Skip"}
FENCE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.S | re.I)


def _strip_line_comments(text: str) -> str:
    """Drop // comments that sit outside JSON strings. Chat sometimes prefixes them."""
    out = []
    i = 0
    n = len(text)
    in_str = False
    esc = False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] not in "\r\n":
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _from_parsed(raw) -> list[dict] | None:
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict):
        if any(k in raw for k in ("ref_id", "score", "decision")) and "results" not in raw:
            return [raw]
        for key in ("results", "jobs", "scores", "items"):
            if isinstance(raw.get(key), list):
                return [x for x in raw[key] if isinstance(x, dict)]
    return None


def _extract_objects(text: str) -> list[dict]:
    """Pull complete score rows even if a later object, or the results wrapper, is cut off."""
    found = []
    seen = set()
    n = len(text)
    i = 0
    while i < n:
        if text[i] != "{":
            i += 1
            continue
        depth = 0
        in_str = False
        esc = False
        j = i
        closed = False
        while j < n:
            ch = text[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        closed = True
                        break
            j += 1
        if not closed:
            i += 1
            continue
        chunk = text[i : j + 1]
        i = j + 1
        try:
            obj = json.loads(chunk)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if not (obj.get("ref_id") or obj.get("score") is not None):
            continue
        key = str(obj.get("ref_id") or "") + "|" + str(obj.get("title") or "")
        if key in seen:
            continue
        seen.add(key)
        found.append(obj)
    return found


def _load(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise SystemExit(f"{path} is empty")

    fenced = FENCE.search(text)
    if fenced:
        text = fenced.group(1).strip()
    text = _strip_line_comments(text).strip()

    try:
        parsed = _from_parsed(json.loads(text))
        if parsed is not None:
            return parsed
    except json.JSONDecodeError as e:
        print(f"[note] full document is not valid JSON ({e}). Trying recovery.")

    repaired = text
    if not repaired.lstrip().startswith(("{", "[")):
        repaired = "[" + repaired
    repaired = re.sub(r",(\s*[}\]])", r"\1", repaired)
    if repaired.count("[") > repaired.count("]"):
        repaired += "]"
    if repaired.count("{") > repaired.count("}"):
        repaired += "}"
    try:
        parsed = _from_parsed(json.loads(repaired))
        if parsed is not None:
            print(f"[note] repaired JSON from {path.name} ({len(parsed)} rows)")
            return parsed
    except json.JSONDecodeError:
        pass

    extracted = _extract_objects(text)
    if extracted:
        print(
            f"[note] kept {len(extracted)} complete score objects. "
            "A later object was truncated or had a bad character — that row was skipped, earlier rows were not."
        )
        return extracted

    raise SystemExit(
        f"Cannot parse scores in {path}. Save valid JSON "
        f'(either {{"results":[...]}} or [{{...}}, ...]). '
        "A paste cut off inside the last object is recovered only for the objects before it."
    )


def _decision(item: dict) -> str | None:
    raw = (item.get("decision") or "").strip().lower()
    if raw in VALID_DECISIONS:
        return VALID_DECISIONS[raw]
    try:
        score = int(item.get("score"))
    except (TypeError, ValueError):
        return None
    if score >= 8:
        return "Apply"
    if score >= 5:
        return "Watch"
    if score >= 1:
        return "Skip"
    return None


def _source_hint(item: dict) -> str | None:
    return item.get("source") or item.get("cluster") or None


def _resolve(db: JobDB, item: dict) -> tuple[dict | None, str]:
    ref_id = str(item.get("ref_id") or "").strip()
    hint = _source_hint(item)
    matches: list[dict] = []
    how = ""

    if ref_id:
        if hint:
            matches = db.find_by_ref_id(ref_id, cluster=hint)
            how = "ref_id+source"
        if not matches:
            matches = db.find_by_ref_id(ref_id)
            how = "ref_id"

    if not matches:
        title = item.get("title") or ""
        company = item.get("company") or ""
        matches = db.find_by_title_company(title, company)
        how = "title+company"

    if not matches:
        return None, "missing"
    if len(matches) > 1 and how != "ref_id+source":
        return None, "ambiguous"
    return matches[0], how


def main() -> None:
    p = argparse.ArgumentParser(description="Write Chat scores back into jobs.sqlite")
    p.add_argument("scores", nargs="?", default=DEFAULT_SCORES)
    p.add_argument("--db", default=DEFAULT_DB)
    p.add_argument(
        "--apply-status",
        action="store_true",
        help="Set jobs.status from decision (Apply / Watch / Skip)",
    )
    p.add_argument(
        "--reset",
        action="store_true",
        help="Strip LLM score metadata and set status back to New. Does not read a score file.",
    )
    args = p.parse_args()

    if args.reset:
        n, total = reset_llm_scores(args.db, status="New")
        print(
            f"Reset {n} rows in {Path(args.db).resolve()} "
            f"({total} total). status='New', score fields removed."
        )
        return

    scores_path = Path(args.scores)
    if not scores_path.exists():
        raise SystemExit(
            f"Score file not found: {scores_path.resolve()}\n"
            f"Save the Chat JSON as {DEFAULT_SCORES} next to jobs.sqlite, then retry."
        )

    items = _load(scores_path)
    db = JobDB(args.db)
    db_n = db.count_jobs()
    print(f"DB {Path(args.db).resolve()} has {db_n} rows. Score file has {len(items)} items.")
    if db_n == 0:
        raise SystemExit("Database is empty. Run job_scraper.py first, then export_score_pack.py.")

    stats = {"updated": 0, "ambiguous": 0, "missing": 0, "bad": 0, "protected": 0}
    missing_rows = []

    for item in items:
        if not isinstance(item, dict):
            stats["bad"] += 1
            continue
        ref_id = str(item.get("ref_id") or "").strip()
        if not ref_id and not item.get("title"):
            stats["bad"] += 1
            print(f"[skip] no ref_id or title")
            continue

        row, how = _resolve(db, item)
        if how == "missing" or row is None:
            stats["missing"] += 1
            missing_rows.append((ref_id, item.get("title")))
            print(f"[missing] ref_id={ref_id}  {item.get('title')}")
            continue
        if how == "ambiguous":
            stats["ambiguous"] += 1
            print(f"[ambiguous] ref_id={ref_id}  {item.get('title')} — add source to the JSON")
            continue

        decision = _decision(item)
        try:
            score = int(item.get("score"))
        except (TypeError, ValueError):
            score = None

        patch = {
            "score": score,
            "score_decision": decision,
            "score_reason": item.get("reason") or "",
            "score_lane": item.get("lane") or "",
            "score_signals": item.get("signals") or {},
            "score_source_file": scores_path.name,
        }
        new_status = decision if args.apply_status and decision else None
        if new_status and status_blocks_status_write(row.get("status")):
            new_status = None
        if is_protected(row.get("status")):
            stats["protected"] += 1
            print(
                f"[protected] {row['source']} {row['ref_id']}  "
                f"status={row.get('status')}  skipped  {row.get('title')}"
            )
            continue
        try:
            ok = db.merge_metadata(row["base_url"], row["ref_id"], patch, status=new_status)
        except ProtectedStatusError as e:
            stats["protected"] += 1
            print(f"[protected] {row.get('ref_id')}  {e}")
            continue
        except Exception as e:
            stats["bad"] += 1
            print(f"[bad] ref_id={ref_id}  {item.get('title')}  {type(e).__name__}: {e}")
            continue
        if not ok:
            stats["missing"] += 1
            continue
        stats["updated"] += 1
        print(
            f"[ok] {row['source']} {row['ref_id']}  score={score}  "
            f"{decision or '-'}  via {how}  {row.get('title')}"
        )

    db.close()
    print(
        f"\nUpdated {stats['updated']}  missing {stats['missing']}  "
        f"ambiguous {stats['ambiguous']}  bad {stats['bad']}  "
        f"protected {stats['protected']}"
    )
    if stats["updated"] and not args.apply_status:
        print("Status column left unchanged. Re-run with --apply-status to write Apply/Watch/Skip.")
    if stats["missing"]:
        print(
            "\n[missing] means that ref_id is not in this jobs.sqlite.\n"
            "Partial Chat replies are OK — only listed jobs are written.\n"
            "If you expected more matches: score the file from\n"
            "  python export_score_pack.py\n"
            "on THIS database, not a different jobs.json / website dump."
        )


if __name__ == "__main__":
    main()
