"""Every JEV call, one row each, in the jev_calls table. jev_scorer.py writes it; api.py reads it.

What a row holds (no key, no ad text, no profile text):
  run_id         the orchestrator run (JEV_RUN_ID), or "" for a manual scorer run
  call_kind      "ad" or "fit" for a job; "canary" for a golden job of the stability canary
  question_set   "ad" or "fit": which questions the call asked (a canary job makes one of each)
  model, request_hash (sha256 of model + state + questions, first 16 hex), latency_ms, tokens
  answers_json   {question: probability}. A noul gives P(true). Choice and score answers give
                 the chosen value; their full distribution is in choice_probs_json.
  choice_probs_json  {question: {option: probability}} for the family choice and the fit score
  error_category auth, rate_limit, timeout, schema or other. Empty when the call worked.
  Inputs: title, company, source, category, desc_chars, desc_truncated (shorter than the database
  copy), fs_roster (the banks roster names the employer).
  Outcome of the job's call pair (the same on the ad row and the fit row): decision, reason,
  anzsco_score (0-100), fit_level (JEV 0-4), fit_score (fit_level x 25, "fit to candidate", 0-100),
  tier (match_tier.py), deciding_p, deciding_question.

A failed attempt is a row too (error_category set, no answers). A retry is a new row.

origin "stats_backfill" rows come from jev_calls_backfill.py: runs scored before this table
existed, rebuilt from the pack stats files. They have no choice distributions and no request
hash, and the ad row holds the job's total latency and tokens (the fit row has none).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

import match_tier

SCHEMA = """
CREATE TABLE IF NOT EXISTS jev_calls (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id             TEXT NOT NULL DEFAULT '',
    base_url           TEXT NOT NULL DEFAULT '',
    ref_id             TEXT NOT NULL,
    call_kind          TEXT NOT NULL CHECK (call_kind IN ('ad', 'fit', 'canary')),
    question_set       TEXT NOT NULL CHECK (question_set IN ('ad', 'fit')),
    attempt            INTEGER NOT NULL DEFAULT 1,
    model              TEXT NOT NULL DEFAULT '',
    request_hash       TEXT NOT NULL DEFAULT '',
    answers_json       TEXT NOT NULL DEFAULT '{}',
    choice_probs_json  TEXT NOT NULL DEFAULT '{}',
    title              TEXT NOT NULL DEFAULT '',
    company            TEXT NOT NULL DEFAULT '',
    source             TEXT NOT NULL DEFAULT '',
    category           TEXT NOT NULL DEFAULT '',
    desc_chars         INTEGER,
    desc_truncated     INTEGER,
    fs_roster          INTEGER,
    decision           TEXT CHECK (decision IN ('accept', 'reject', 'unknown')),
    reason             TEXT,
    anzsco_score       REAL,
    fit_level          REAL,
    fit_score          REAL,
    tier               TEXT CHECK (tier IN ('top', 'highlight', 'review', 'below')),
    deciding_p         REAL,
    deciding_question  TEXT,
    latency_ms         INTEGER,
    tokens             INTEGER,
    error_category     TEXT NOT NULL DEFAULT '',
    origin             TEXT NOT NULL DEFAULT 'scorer' CHECK (origin IN ('scorer', 'stats_backfill')),
    created_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jev_calls_run ON jev_calls (run_id, created_at);
CREATE INDEX IF NOT EXISTS jev_calls_job ON jev_calls (ref_id, base_url, created_at);
"""

COLUMNS = ("run_id", "base_url", "ref_id", "call_kind", "question_set", "attempt", "model", "request_hash",
           "answers_json", "choice_probs_json", "title", "company", "source", "category", "desc_chars",
           "desc_truncated", "fs_roster", "decision", "reason", "anzsco_score", "fit_level", "fit_score", "tier",
           "deciding_p", "deciding_question", "latency_ms", "tokens", "error_category", "origin", "created_at")


DEFAULTS = {"run_id": "", "base_url": "", "attempt": 1, "model": "", "request_hash": "", "answers_json": "{}",
            "choice_probs_json": "{}", "title": "", "company": "", "source": "", "category": "",
            "error_category": "", "origin": "scorer"}


def ensure(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def request_hash(model: str, state: str, questions: dict) -> str:
    """Identifies the request without storing it. The key is not part of the request body."""
    qs = {k: (q.model_dump() if hasattr(q, "model_dump") else getattr(q, "__dict__", q)) for k, q in sorted(questions.items())}
    blob = json.dumps({"model": model, "state": state, "questions": qs}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def split_answers(answers: dict) -> tuple[dict, dict]:
    """{q: p or value}, {q: {option: p}} from the SDK answers (model_dump form)."""
    flat, probs = {}, {}
    for k, a in answers.items():
        kind = a.get("type")
        if kind == "noul":
            flat[k] = round(float(a["noul"]), 4)
        elif kind == "choice":
            flat[k] = a.get("choice")
            probs[k] = {o: round(float(p), 4) for o, p in (a.get("probabilities") or {}).items()}
        elif kind == "score":
            flat[k] = round(float(a.get("score", 0)), 4)
            probs[k] = {o: round(float(p), 4) for o, p in (a.get("probabilities") or {}).items()}
    return flat, probs


def deciding(answers: dict, threshold: float, min_core: int, core: list[str], disqualifiers: list[str],
             allowed_families: set[str]) -> tuple[Optional[float], Optional[str]]:
    """The one probability the decision turns on, and its question.

    reject by a disqualifier: the highest disqualifier p.
    reject by family: the chosen family's probability.
    accept, or reject for too few core tasks: the min_core-th highest core p (the one that has to
    stay at or above the threshold for an accept).
    """
    if not answers:
        return None, None
    p = lambda k: float(answers[k]["noul"])  # noqa: E731
    dq = [(p(k), k) for k in disqualifiers if k in answers and p(k) >= threshold]
    if dq:
        return max(dq)
    fam = answers.get("family", {})
    if fam and fam.get("choice") not in allowed_families:
        return round(float((fam.get("probabilities") or {}).get(fam.get("choice"), fam.get("confidence") or 0)), 4), "family"
    cores = sorted(((p(f"anzsco_{k}"), f"anzsco_{k}") for k in core if f"anzsco_{k}" in answers), reverse=True)
    if len(cores) < min_core:
        return None, None
    return round(cores[min_core - 1][0], 4), cores[min_core - 1][1]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def outcome(decision: dict, deciding_pq: tuple) -> dict:
    fit = decision.get("fit")
    return {"decision": decision.get("decision"), "reason": decision.get("reason"),
            "anzsco_score": decision.get("anzsco"), "fit_score": fit,
            "fit_level": None if fit is None else round(fit / 25, 3),
            "tier": match_tier.match_tier(decision.get("anzsco"), fit),
            "deciding_p": deciding_pq[0], "deciding_question": deciding_pq[1]}


def write(conn: sqlite3.Connection, rows: list[dict]) -> int:
    if not rows:
        return 0
    ensure(conn)
    conn.executemany(f"INSERT INTO jev_calls ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                     [tuple(DEFAULTS[c] if r.get(c) is None and c in DEFAULTS else r.get(c) for c in COLUMNS)
                      for r in rows])
    conn.commit()
    return len(rows)



def _row(r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    d["answers"] = json.loads(d.pop("answers_json") or "{}")
    d["choice_probs"] = json.loads(d.pop("choice_probs_json") or "{}")
    for b in ("desc_truncated", "fs_roster"):
        d[b] = None if d[b] is None else bool(d[b])
    return d


def where(f: dict) -> tuple[str, list]:
    parts, args = [], []
    for col in ("run_id", "ref_id", "base_url", "call_kind", "decision", "tier"):
        vals = f.get(col)
        if vals:
            vals = vals if isinstance(vals, list) else [vals]
            parts.append(f"{col} IN ({', '.join('?' * len(vals))})")
            args += vals
    if f.get("error") is True:
        parts.append("error_category != ''")
    elif f.get("error") is False:
        parts.append("error_category = ''")
    elif isinstance(f.get("error"), str) and f["error"]:
        parts.append("error_category = ?")
        args.append(f["error"])
    if f.get("since"):
        parts.append("created_at >= ?")
        args.append(f["since"])
    if f.get("until"):
        parts.append("created_at < ?")
        args.append(f["until"])
    return (" WHERE " + " AND ".join(parts)) if parts else "", args


def _pct(values: list[int], q: float) -> Optional[int]:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, max(0, round(q * (len(s) - 1))))]


def list_calls(conn: sqlite3.Connection, f: dict, limit: int = 500, offset: int = 0) -> dict:
    ensure(conn)
    w, args = where(f)
    total = conn.execute(f"SELECT COUNT(*) FROM jev_calls{w}", args).fetchone()[0]
    rows = conn.execute(f"SELECT * FROM jev_calls{w} ORDER BY created_at, id LIMIT ? OFFSET ?",
                        [*args, limit, offset]).fetchall()
    every = conn.execute(f"SELECT question_set, decision, tier, error_category, latency_ms FROM jev_calls{w}", args).fetchall()
    ad = [r for r in every if r["question_set"] == "ad" and not r["error_category"]]
    lat = [r["latency_ms"] for r in every if r["latency_ms"] is not None and not r["error_category"]]
    summary = {
        "calls": len(every),
        "jobs": len(ad),
        "decisions": {d: sum(r["decision"] == d for r in ad) for d in ("accept", "reject", "unknown")},
        "tiers": {t: sum(r["tier"] == t for r in ad) for t in match_tier.TIERS},
        "errors": sum(bool(r["error_category"]) for r in every),
        "errors_by_category": {c: sum(r["error_category"] == c for r in every)
                               for c in sorted({r["error_category"] for r in every if r["error_category"]})},
        "latency_p50_ms": _pct(lat, 0.5),
        "latency_p95_ms": _pct(lat, 0.95),
    }
    return {"total": int(total), "offset": offset, "limit": limit, "rows": [_row(r) for r in rows], "summary": summary}


def get_call(conn: sqlite3.Connection, call_id: int) -> Optional[dict]:
    ensure(conn)
    r = conn.execute("SELECT * FROM jev_calls WHERE id = ?", (call_id,)).fetchone()
    return _row(r) if r else None


def calls_for_job(conn: sqlite3.Connection, ref_id: str, base_url: Optional[str] = None) -> list[dict]:
    ensure(conn)
    sql, args = "SELECT * FROM jev_calls WHERE ref_id = ?", [ref_id]
    if base_url:
        sql += " AND base_url IN (?, '')"
        args.append(base_url)
    return [_row(r) for r in conn.execute(sql + " ORDER BY created_at, id", args)]


def pair_of(conn: sqlite3.Connection, call: dict) -> Optional[dict]:
    """The other call of the same job in the same run and attempt (ad <-> fit)."""
    other = "fit" if call["question_set"] == "ad" else "ad"
    r = conn.execute("SELECT * FROM jev_calls WHERE run_id = ? AND ref_id = ? AND call_kind = ? AND question_set = ?"
                     " AND error_category = '' ORDER BY abs(julianday(created_at) - julianday(?)) LIMIT 1",
                     (call["run_id"], call["ref_id"], "canary" if call["call_kind"] == "canary" else other, other,
                      call["created_at"])).fetchone()
    return _row(r) if r else None


def run_ids(conn: sqlite3.Connection) -> list[dict]:
    ensure(conn)
    return [dict(r) for r in conn.execute(
        "SELECT run_id, COUNT(*) AS calls, MIN(created_at) AS first_at, MAX(created_at) AS last_at,"
        " SUM(error_category != '') AS errors FROM jev_calls GROUP BY run_id ORDER BY first_at DESC")]


QUESTIONS: tuple[tuple[str, str, str], ...] = (
    ("anzsco_t1", "context", "T1 Evaluates systems, structures or the operating model"),
    ("anzsco_t2", "context", "T2 Talks with staff or observes work"),
    ("anzsco_t3", "context", "T3 Develops solutions or more efficient methods"),
    ("anzsco_t4", "core", "T4 Analyses how the work is done (work study)"),
    ("anzsco_t5", "core", "T5 Records workflows, process maps or procedures"),
    ("anzsco_t6", "core", "T6 Recommends method or structure changes"),
    ("anzsco_t7", "core", "T7 Puts approved changes into effect"),
    ("anzsco_t8", "core", "T8 Reviews procedures and reports gaps"),
    ("ex_ict", "disqualifier", "ICT business or systems analysis"),
    ("ex_engineer", "disqualifier", "Engineering"),
    ("ex_product", "disqualifier", "Product management"),
    ("ex_manager", "disqualifier", "Runs a function or department"),
    ("ex_consult", "disqualifier", "Work for external clients"),
    ("ex_line_manager", "disqualifier", "Direct reports as a core duty"),
    ("family", "family", "Occupation family (choice)"),
    ("fs", "fs", "Financial services employer"),
)


def questions(call: dict, threshold: float, allowed_families: set[str]) -> list[dict]:
    """The 16 ad questions of one ad call with their probabilities. Family shows the chosen option."""
    a, probs = call.get("answers") or {}, call.get("choice_probs") or {}
    out = []
    for qid, group, label in QUESTIONS:
        v = a.get(qid)
        if group == "family":
            dist = probs.get("family") or {}
            out.append({"id": qid, "group": group, "label": label, "p": dist.get(v) if v else None,
                        "choice": v, "passes": None if v is None else v in allowed_families})
        else:
            p = None if v is None else float(v)
            out.append({"id": qid, "group": group, "label": label, "p": p, "choice": None,
                        "passes": None if p is None else (p >= threshold) if group in ("core", "context") else
                        (p < threshold) if group == "disqualifier" else None})
    return out
