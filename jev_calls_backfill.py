"""Rebuild jev_calls rows for runs scored before the table existed, from the pack stats files.

    python jev_calls_backfill.py [--db PATH]

Reads exports/packs/STATS/run_<run_id>_s*.json and the matching pack (exports/packs/OLD or
exports/packs) for the inputs. Writes one ad row and one fit row per scored job, and one ad row
per failed job, all with origin "stats_backfill". A run that already has rows is skipped, so a
second run of this script changes nothing. No call is made to JEV.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import jev_calls
from job_db import resolve_db_path

ROOT = Path(__file__).resolve().parent
PACKS = ROOT / "exports" / "packs"
NAME = re.compile(r"^run_(\d{8}_\d{6}_[0-9a-f]{4})_s\d+_n\d+\.json$")


def _utc(local_iso: str) -> str:
    """Stats times are box-local without a zone (datetime.now()). Store UTC like the scorer."""
    return datetime.fromisoformat(local_iso).astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _num(v):
    return None if v in ("", None) else float(v)


def rows_from_stats(stats: dict, pack: list[dict], run_id: str, db: sqlite3.Connection,
                    threshold: float, min_core: int, core: list[str], dq: list[str], allowed: set[str]) -> list[dict]:
    jobs = {str(j.get("ref_id")): j for j in pack}
    at = _utc(stats["written_at"])
    out = []
    for s in stats.get("jobs", []):
        ref = str(s["ref_id"])
        job = jobs.get(ref, {})
        stored = db.execute("SELECT base_url, length(description) AS n, json_extract(metadata_json, '$.search_mode') AS mode"
                            " FROM jobs WHERE ref_id = ? LIMIT 1", (ref,)).fetchone()
        desc = job.get("description") or ""
        base = {"run_id": run_id, "ref_id": ref, "base_url": stored["base_url"] if stored else "",
                "title": job.get("title") or "", "company": job.get("company") or "",
                "source": job.get("cluster") or "", "category": (stored["mode"] if stored else None) or job.get("lane") or "",
                "desc_chars": len(desc) if job else None,
                "desc_truncated": None if not stored or stored["n"] is None or not job else int(len(desc) < stored["n"]),
                "fs_roster": int(s.get("financial_services_source") == "roster"),
                "model": s.get("jev_model") or "", "origin": "stats_backfill", "created_at": at, "attempt": 1}
        if s.get("error_category"):
            out.append({**base, "call_kind": "ad", "question_set": "ad", "error_category": s["error_category"]})
            continue
        flat = json.loads(s.get("jev_answers") or "{}")
        if not flat:
            continue
        ad = {k: v for k, v in flat.items() if k != "fit"}
        anzsco, fit = _num(s.get("ANZSCO_224712_SCORE")), _num(s.get("FIT_SCORE"))
        nested = {k: ({"type": "choice", "choice": v} if isinstance(v, str) else {"type": "noul", "noul": v})
                  for k, v in ad.items()}
        p, q = jev_calls.deciding(nested, threshold, min_core, core, dq, allowed)
        outcome = {"decision": s.get("JEV_DECISION") or None, "anzsco_score": anzsco, "fit_score": fit,
                   "fit_level": None if fit is None else round(fit / 25, 3),
                   "tier": jev_calls.match_tier.match_tier(anzsco, fit), "deciding_p": p, "deciding_question": q,
                   "reason": None}
        lat, tok = s.get("jev_latency_ms"), s.get("jev_input_tokens")
        out.append({**base, **outcome, "call_kind": "ad", "question_set": "ad",
                    "answers_json": json.dumps(ad, separators=(",", ":")),
                    "latency_ms": int(lat) if lat not in ("", None) else None,
                    "tokens": int(tok) if tok not in ("", None) else None})
        out.append({**base, **outcome, "call_kind": "fit", "question_set": "fit",
                    "answers_json": json.dumps({"fit": flat.get("fit")}, separators=(",", ":"))})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db")
    args = ap.parse_args(argv)
    import jev_scorer as js
    db = sqlite3.connect(str(resolve_db_path(args.db)), timeout=30)
    db.row_factory = sqlite3.Row
    jev_calls.ensure(db)
    total = 0
    for path in sorted((PACKS / "STATS").glob("run_*.json")):
        m = NAME.match(path.name)
        if not m:
            continue
        run_id = m.group(1)
        if db.execute("SELECT 1 FROM jev_calls WHERE run_id = ? LIMIT 1", (run_id,)).fetchone():
            print(f"{path.name}: run {run_id} already has calls, skipped")
            continue
        pack_path = next((p for p in (PACKS / "OLD" / path.name, PACKS / path.name) if p.exists()), None)
        pack = json.loads(pack_path.read_text(encoding="utf-8")) if pack_path else []
        rows = rows_from_stats(json.loads(path.read_text(encoding="utf-8")), pack, run_id, db, js.NOUL_YES,
                               js.MIN_CORE, list(js.ANZSCO_CORE), list(js.DISQUALIFIERS), js.ALLOWED_FAMILIES)
        total += jev_calls.write(db, rows)
        print(f"{path.name}: {len(rows)} row(s) for run {run_id}")
    db.close()
    print(f"{total} row(s) written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
