"""Apply 224712 fit CSVs to the register: score 0 -> Skip, score > 0 -> Pending Review.

Shared by the Streamlit Score page and POST /api/import/fit-csv. Only New / Apply / Watch rows
move (job_db.SCORE_MOVABLE). Any other status, a lock or a verdict, stays unless unlock_live is set.
"""
from __future__ import annotations

import csv
import io

from job_db import (
    BY_IMPORT,
    SCORER_REJECT_STATUS,
    STATUS_REVIEWED,
    JobDB,
    ProtectedStatusError,
    score_may_move,
)

REQUIRED = ("ref_id", "ANZSCO_224712_SCORE")


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def _score(raw) -> int | None:
    text = str(raw if raw is not None else "").strip()
    if not text or text.lower() in {"nan", "none"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def apply_fit_csvs(db: JobDB, files: list[tuple[str, bytes]], unlock_live: bool = False) -> dict:
    counts = {"files": 0, "rows": 0, "updated": 0, "same": 0, "missing": 0, "locked": 0, "bad": 0}
    log: list[str] = []
    for name, raw in files:
        counts["files"] += 1
        reader = csv.DictReader(io.StringIO(_decode(raw)))
        reader.fieldnames = [str(c).strip() for c in (reader.fieldnames or [])]
        if any(col not in reader.fieldnames for col in REQUIRED):
            counts["bad"] += 1
            log.append(f"[bad] {name} needs columns ref_id and ANZSCO_224712_SCORE")
            continue
        for rec in reader:
            counts["rows"] += 1
            ref_id = str(rec.get("ref_id") or "").strip()
            if ref_id.endswith(".0"):
                ref_id = ref_id[:-2]
            score = _score(rec.get("ANZSCO_224712_SCORE"))
            if not ref_id or score is None:
                counts["bad"] += 1
                log.append(f"[bad] {name} ref_id={ref_id or '?'} score={rec.get('ANZSCO_224712_SCORE')!r}")
                continue
            target = SCORER_REJECT_STATUS if score == 0 else STATUS_REVIEWED
            matches = db.find_by_ref_id(ref_id)
            rows = [m for m in matches if str(m.get("ref_id")) == ref_id] or matches
            if not rows:
                counts["missing"] += 1
                log.append(f"[miss] {ref_id}  {rec.get('company') or ''} — {rec.get('title') or ''}")
                continue
            for row in rows:
                current = row.get("status") or ""
                if not score_may_move(current) and not unlock_live:
                    counts["locked"] += 1
                    log.append(f"[locked] {ref_id} stays {current}")
                    continue
                try:
                    db.set_status(row["base_url"], row["ref_id"], target, force=unlock_live, by=BY_IMPORT)
                except ProtectedStatusError as e:
                    counts["locked"] += 1
                    log.append(f"[locked] {ref_id}  {e}")
                    continue
                patch = {
                    "fit_224712_score": score,
                    "fit_224712_gate": str(rec.get("gate") or ""),
                    "fit_224712_reviewer": str(rec.get("reviewer") or ""),
                    "fit_224712_keep": str(rec.get("keep_for_review") or ""),
                    "fit_224712_evidence": str(rec.get("evidence") or ""),
                    "fit_224712_file": name,
                }
                try:
                    db.merge_metadata(row["base_url"], row["ref_id"], patch)
                except ProtectedStatusError:
                    pass
                if current == target:
                    counts["same"] += 1
                    log.append(f"[same] {ref_id} already {target}  score={score}")
                else:
                    counts["updated"] += 1
                    log.append(f"[ok] {ref_id}  {current} -> {target}  score={score}")
    return {"counts": counts, "log": log}
