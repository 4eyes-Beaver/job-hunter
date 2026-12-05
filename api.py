#!/usr/bin/env python3
"""
FastAPI backend for the job-ops UIs (web/, and parts of app.py).

JobDB stays the only writer and owns the lock rules. Every GET is read-only.
Run: uvicorn api:app --reload --port 8000

Env:
  JOB_API_CORS_ORIGINS  comma list of browser origins (default: the Vite dev and preview ports)
  JOB_DB_PATH            the database, relative to this folder (job_db.resolve_db_path)
  TYPESAFE_KEY_FILE      the scorer's key file (jev_key.py)
  Both can be set in .env.local in this folder.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

import jev_scorer
import orchestrator
import url_intake
import apply_desk
import jev_calls
import match_tier as tiers
import run_health
import impact as impact_metrics
import run_log as runlog
import run_search
from fit_csv import apply_fit_csvs
from job_db import (
    ALLOWED_FORWARD,
    USER_FORWARD,
    CANONICAL_STATUSES,
    NO_REPLY_AFTER_DAYS,
    PROTECTED_STATUSES,
    SEMI_PROTECTED_STATUSES,
    STATUS_APPLIED,
    STATUS_APPLY,
    STATUS_IN_QUEUE,
    STATUS_INTERVIEW,
    STATUS_NEW,
    STATUS_REVIEWED,
    UNLOCK_NONE,
    BY_USER,
    JobDB,
    ProtectedStatusError,
    StatusConflictError,
    applied_at_of,
    load_local_env,
    lock_kind,
    normalize_status,
    resolve_db_path,
)

load_local_env()

API_VERSION = 2
ROOT = Path(__file__).resolve().parent
LOG_DIR = ROOT / "logs"
LAUNCHES = LOG_DIR / "api_launches.json"
DEFAULT_CORS = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"
BOARDS = ("linkedin", "seek", "efinancialcareers", "indeed")
TRACKED = ("Applied", "Interview", "Rejected", "No Reply after applied", "Likely Auto-Filtered")
LIVE_STATUSES = ("Applied", "Interview", "No Reply after applied")


def cors_origins() -> list[str]:
    raw = os.environ.get("JOB_API_CORS_ORIGINS", DEFAULT_CORS)
    return [o.strip() for o in raw.split(",") if o.strip()]


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """On startup, a run left unfinished by a stopped API or process is marked failed so Resume can pick it up."""
    try:
        store = orchestrator.RunStore(resolve_db_path())
        try:
            orchestrator.reap_interrupted(store)
        finally:
            store.close()
    except sqlite3.Error as error:
        print(f"[api] could not check for interrupted runs: {error}")
    yield


app = FastAPI(title="Job Intelligence API", version=str(API_VERSION), lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)


def _db() -> JobDB:
    return JobDB(resolve_db_path())



Status = Literal[
    "New", "Watch", "Apply", "In queue", "Skip", "Pending Review", "Passed",
    "Applied", "Interview", "Rejected", "No Reply after applied", "Likely Auto-Filtered",
]
LockKind = Literal["protected", "reviewed"]
Decision = Literal["accept", "reject", "unknown"]
UnlockScope = Literal["none", "all"]
RunState = Literal["queued", "scraping", "exporting", "scoring", "done", "failed"]
Severity = Literal["ok", "warn", "fail"]
FlagKind = Literal["near_threshold", "fs_disagree", "contradiction"]


class JobKey(BaseModel):
    base_url: str
    ref_id: str


class JobFlag(BaseModel):
    """A reason to look at the job again, from the run health checks."""
    flag: FlagKind
    run_id: str
    detail: str


class JobRow(JobKey):
    cluster: str
    title: str
    company: str
    location: str
    status: Status
    lock: Optional[LockKind]
    link: str
    first_seen_at: str
    last_seen_at: str
    anzsco_score: Optional[float]
    fit_score: Optional[float]
    jev_decision: Optional[Decision]
    jev_reason: Optional[str]
    jev_family: Optional[str]
    is_financial_services: Optional[bool]
    lane: Optional[str]
    keyword: Optional[str]
    search_mode: Optional[str]
    applied_at: Optional[str]
    tier: tiers.Tier
    flags: list[JobFlag] = []


class JobPage(BaseModel):
    total: int
    offset: int
    limit: int
    rows: list[JobRow]
    tier_counts: dict[str, int]


class Criterion(BaseModel):
    id: str
    p: Optional[float]
    question: str
    met: bool


class Evidence(BaseModel):
    threshold: float
    min_core: int
    core: list[Criterion]
    context: list[Criterion]
    disqualifiers: list[Criterion]
    family: Optional[str]
    family_allowed: Optional[bool]
    fit_level: Optional[float]


class HistoryEvent(BaseModel):
    at: str
    event: Literal["first_seen", "status", "applied", "interview", "rejected", "last_seen"]
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    forced: Optional[bool] = None
    by: Optional[Literal["user", "jev", "import", "system"]] = None
    source: Literal["logged", "stamp"]


class JobDetail(JobRow):
    description: str
    fit_evidence: Optional[str]
    financial_services_source: Optional[str]
    jev_model: Optional[str]
    evidence: Optional[Evidence]
    history: list[HistoryEvent]
    metadata: dict[str, Any]


FOLLOW_UP_AFTER_DAYS = 7


class WorkQueue(BaseModel):
    """What waits on you, split by the action it needs. Counts of jobs, never of calls."""
    decide: int
    decide_borderline: int
    triage: int
    follow_up: int
    interview: int
    follow_up_after_days: int = FOLLOW_UP_AFTER_DAYS


class Facets(BaseModel):
    total: int
    by_status: dict[str, int]
    by_board: dict[str, int]
    by_lane: dict[str, int]
    by_category: dict[str, int]
    by_decision: dict[str, int]
    by_tier: dict[str, int]
    by_flag: dict[str, int] = Field(default_factory=dict, description="Jobs with each Check scoring flag (any run)")
    tier_by_status: dict[str, dict[str, int]] = Field(default_factory=dict, description="Jobs per tier inside each status")
    work_queue: Optional[WorkQueue] = None


CallKind = Literal["ad", "fit", "canary"]
CallDecision = Literal["accept", "reject", "unknown"]


class JevCall(BaseModel):
    """One JEV call from the jev_calls table (jev_calls.py). No key, no ad text."""
    id: int
    run_id: str
    base_url: str
    ref_id: str
    call_kind: CallKind
    question_set: Literal["ad", "fit"]
    attempt: int
    model: str
    request_hash: str
    answers: dict[str, Any]
    choice_probs: dict[str, dict[str, float]]
    title: str
    company: str
    source: str
    category: str
    desc_chars: Optional[int]
    desc_truncated: Optional[bool]
    fs_roster: Optional[bool]
    decision: Optional[CallDecision]
    reason: Optional[str]
    anzsco_score: Optional[float]
    fit_level: Optional[float]
    fit_score: Optional[float]
    tier: Optional[tiers.Tier]
    deciding_p: Optional[float]
    deciding_question: Optional[str]
    latency_ms: Optional[int]
    tokens: Optional[int]
    error_category: str
    origin: Literal["scorer", "stats_backfill"]
    created_at: str
    flags: list[FlagKind] = Field(default_factory=list, description="Check scoring flags for this job in this run")


class JevCallSummary(BaseModel):
    calls: int
    jobs: int
    decisions: dict[str, int]
    tiers: dict[str, int]
    errors: int
    errors_by_category: dict[str, int]
    latency_p50_ms: Optional[int]
    latency_p95_ms: Optional[int]


class JevCallPage(BaseModel):
    total: int
    offset: int
    limit: int
    rows: list[JevCall]
    summary: JevCallSummary


class JevQuestion(BaseModel):
    id: str
    group: Literal["core", "context", "disqualifier", "family", "fs"]
    label: str
    p: Optional[float]
    choice: Optional[str]
    passes: Optional[bool]


class JevCallDetail(BaseModel):
    call: JevCall
    pair: Optional[JevCall]
    questions: list[JevQuestion]
    threshold: float
    flags: list[JobFlag]
    may_be_cut: bool


class JevRunCalls(BaseModel):
    run_id: str
    calls: int
    first_at: str
    last_at: str
    errors: int


class JevMeta(BaseModel):
    threshold: float
    min_core: int
    model: Optional[str]
    allowed_families: list[str]


class TierMeta(BaseModel):
    high: float
    mid: float


class Meta(BaseModel):
    api_version: int
    tiers: TierMeta
    statuses: list[Status]
    protected: list[Status]
    semi_protected: list[Status]
    allowed_forward: dict[str, list[Status]]
    user_forward: dict[str, list[Status]]
    boards: list[str]
    lanes: list[str]
    categories: list[str]
    run_categories: list[str]
    no_reply_after_days: int
    jev: JevMeta
    db_path: str


class StatusBody(BaseModel):
    base_url: str
    ref_id: str
    status: str
    force: bool = False


class DeskQueueBody(BaseModel):
    base_url: str
    ref_id: str
    recipient: Literal["hiring_manager", "recruiter"] = "hiring_manager"


class DeskStatus(BaseModel):
    uid: str
    state: Optional[Literal["queued", "grilling", "drafted", "done"]] = None
    files: list[str] = []
    result: Optional[dict[str, Any]] = Field(None, description="out/<uid>/result.json, written by Claude Code")
    old_dir: Optional[str] = None


class BulkItem(JobKey):
    expected_status: Optional[Status] = None


class BulkStatusBody(BaseModel):
    items: list[BulkItem] = Field(max_length=5000)
    status: Status
    unlock: UnlockScope = "none"


class Moved(JobKey):
    from_status: Status
    to_status: Status


class Kept(JobKey):
    status: Status


class Conflict(JobKey):
    status: Optional[Status]
    expected_status: Status


class BulkStatusResult(BaseModel):
    updated: list[Moved]
    unchanged: list[JobKey]
    kept_locked: list[Kept]
    conflicts: list[Conflict] = []
    missing: list[JobKey]


class PromoteResult(BaseModel):
    promoted: int
    keys: list[JobKey]


class IntakeBody(BaseModel):
    urls: str


class IntakeItem(BaseModel):
    url: str
    outcome: str
    status: Optional[str] = None
    recommendation: str = ""
    reason: str = ""


class IntakeResult(BaseModel):
    items: list[IntakeItem]
    scoring: bool


class Bucket(BaseModel):
    key: str
    n: int


class TrackerRow(JobKey):
    status: Status
    title: str
    company: str
    cluster: str
    link: str
    days_open: Optional[int]
    applied_at: Optional[str]
    stamp: Literal["logged", "estimated", ""]
    follow_up: Literal["overdue 14d+", "check 7d+", "live", "closed", "ok"]
    overdue: bool
    follow_up_on: Optional[str] = Field(None, description="Your follow-up date (YYYY-MM-DD), if set.")
    follow_up_note: Optional[str] = None
    followed_up_at: Optional[str] = Field(None, description="When you last sent a follow-up.")


class Funnel(BaseModel):
    total: int
    scored: int
    accepted: int
    applied: int
    interview: int = Field(description="Applications that reached an interview: status Interview, or an "
                                       "interview_at stamp (a rejection after the interview still counts).")


class WeekCount(BaseModel):
    week: str = Field(description="Monday of the week, UTC (YYYY-MM-DD).")
    count: int


class JevAgreement(BaseModel):
    n: int = Field(description="Jobs JEV scored (accept or reject) that you decided.")
    agree: int
    rate: Optional[float]
    accept_but_passed: int
    reject_but_kept: int


class Impact(BaseModel):
    applications_per_week: list[WeekCount]
    applied: int
    replied: int = Field(description="Applications with an employer answer: an interview or a rejection.")
    reply_rate: Optional[float]
    interviews: int
    interview_rate: Optional[float]
    days_to_decision_median: Optional[float] = Field(
        description="Median days from first seen to your first triage move (by=user).")
    days_to_decision_n: int
    jev_agreement: JevAgreement
    target_per_week: int
    applied_this_week: int


class FollowUpBody(JobKey):
    follow_up_on: Optional[str] = Field(None, description="Next follow-up date YYYY-MM-DD, or null to clear.")
    note: str = ""
    followed_up: bool = Field(False, description="True: you sent a follow-up now (stores followed_up_at).")


class ConversionRow(BaseModel):
    key: str
    applied: int
    replied: int
    interviews: int
    reply_rate: float
    interview_rate: float
    low_n: bool = Field(description="Fewer than 5 applications: the rate is not reliable.")


class Conversion(BaseModel):
    by_board: list[ConversionRow]
    by_lane: list[ConversionRow]
    by_level: list[ConversionRow]
    by_fit_band: list[ConversionRow]


class Attention(BaseModel):
    stale_pending: int = Field(description="Pending Review over 7 days old: auto-passed at 14 days.")
    missing_applied_at: int = Field(description="Applications with no logged applied date (estimated).")


class Analytics(BaseModel):
    total: int
    totals: dict[str, int]
    live: int
    no_reply_due: int
    overdue: int
    by_status: list[Bucket]
    by_board: list[Bucket]
    by_lane: list[Bucket]
    by_keyword: list[Bucket]
    by_month: list[Bucket]
    funnel: Funnel
    impact: Impact
    conversion: Conversion
    attention: Attention
    tracker: list[TrackerRow]
    promoted: int = Field(0, description="Always 0. The No Reply move is POST /api/maintenance/promote-no-reply.")


class StreamProgress(BaseModel):
    pct: Optional[float] = None
    keyword_i: Optional[int] = None
    keyword_n: Optional[int] = None
    board: Optional[str] = None
    eta: Optional[str] = None
    phase: Optional[str] = None


class Stream(BaseModel):
    state: str
    attempts: int
    new_jobs: int
    seconds: Optional[float]
    log: Optional[str]
    progress: Optional[StreamProgress]
    found: Optional[int] = None
    duplicates: Optional[int] = None
    database: Optional[str] = None


class Scoring(BaseModel):
    state: Optional[str] = None
    archived: Optional[int] = None
    imported_jobs: Optional[int] = None
    log: Optional[str] = None
    scored: Optional[int] = None
    total: Optional[int] = None
    seconds: Optional[float] = None


class RunOut(BaseModel):
    run_id: str
    state: RunState
    owner_alive: bool
    started_at: str
    updated_at: str
    finished_at: Optional[str]
    error: Optional[str]
    failed_step: Optional[str]
    options: dict[str, Any]
    streams: dict[str, Stream]
    packs: list[str]
    packed_jobs: Optional[int]
    scoring: Optional[Scoring]
    promoted_no_reply: Optional[int]
    health: Optional[Severity] = None
    checks_warn: int = 0
    checks_fail: int = 0
    status_before: Optional[dict[str, int]] = None
    status_after: Optional[dict[str, int]] = None


class RunEvent(BaseModel):
    id: int
    ts: str
    step: str
    level: Literal["info", "warn", "error"]
    message: str
    counts: dict[str, Any]


class RunEvents(BaseModel):
    """events is empty for a run that finished before run_events existed; the full log still has its child logs."""
    run_id: str
    events: list[RunEvent]
    status_before: Optional[dict[str, int]]
    status_after: Optional[dict[str, int]]
    log_file: Optional[str]


class Integrity(BaseModel):
    """Checks on the database itself, not on one run: stray databases, lost run history, lost scores."""
    health: Optional[Severity]
    checks: list[RunCheck]


class RunCheck(BaseModel):
    check: str
    severity: Severity
    value: Optional[float]
    observed: Optional[str]
    threshold: Optional[str]
    detail: str
    created_at: str


class RunHealth(BaseModel):
    """health is null until the run has finished and its checks are written."""
    run_id: Optional[str]
    health: Optional[Severity]
    checks: list[RunCheck]


class RunStartBody(BaseModel):
    mode: Literal["run-all", "auto-score"] = "run-all"
    limit: int = Field(50, ge=1, le=200)
    parallel: int = Field(3, ge=1, le=3)
    max_queries: int = Field(0, ge=0, le=100)
    max_jobs: int = Field(0, ge=0)
    categories: Optional[list[str]] = None
    statuses: Optional[list[str]] = None


class PackPreview(BaseModel):
    statuses: list[str]
    to_pack: int
    with_status: int
    in_waiting_packs: int
    max_jobs: int
    scorable: list[str]
    locked: list[str]


class RunStarted(BaseModel):
    run_id: Optional[str]
    log: str


class LogTail(BaseModel):
    source: str
    path: Optional[str]
    lines: list[str]


class Preflight(BaseModel):
    ok: bool
    problems: list[str]
    key_loaded: bool
    waiting_packs: int
    threshold: float
    min_core: int


class EvalSplit(BaseModel):
    jobs: Optional[int]
    precision: Optional[float]
    recall: Optional[float]
    flip_rate: Optional[float]
    fit_spearman: Optional[float]
    fs_accuracy: Optional[float]
    latency_median_s: Optional[float]


class EvalRun(BaseModel):
    name: str
    splits: dict[str, EvalSplit]


class ScoringOverview(BaseModel):
    preflight: Preflight
    eval_runs: list[EvalRun]
    reports: list[str]


class ImportResult(BaseModel):
    dry_run: bool
    counts: dict[str, int]
    log: list[str]


class ScoresImportBody(BaseModel):
    items: list[dict[str, Any]] = Field(max_length=20000)
    apply_status: bool = False
    dry_run: bool = True


class ScoresImportResult(BaseModel):
    dry_run: bool
    code: int
    log: str



def _num(raw: Any) -> Optional[float]:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _decision(raw: Any) -> Optional[str]:
    text = str(raw or "").strip().lower()
    return text if text in ("accept", "reject", "unknown") else None


def to_row(r: dict) -> dict:
    meta = r.get("metadata") or {}
    fs = r.get("is_financial_services")
    return {
        "base_url": r["base_url"],
        "ref_id": r["ref_id"],
        "cluster": r.get("cluster") or "",
        "title": r.get("title") or "",
        "company": r.get("company") or "",
        "location": r.get("location") or "",
        "status": r["status"],
        "lock": lock_kind(r["status"]),
        "link": r.get("link") or "",
        "first_seen_at": r.get("first_seen_at") or "",
        "last_seen_at": r.get("last_seen_at") or "",
        "anzsco_score": _num(meta.get("anzsco_224712_score")),
        "fit_score": _num(meta.get("fit_224712_score")),
        "jev_decision": _decision(meta.get("jev_decision")),
        "jev_reason": meta.get("jev_reason"),
        "jev_family": meta.get("jev_family") or None,
        "is_financial_services": None if fs is None else bool(fs),
        "lane": meta.get("lane") or meta.get("score_lane"),
        "keyword": meta.get("keyword"),
        "search_mode": meta.get("search_mode"),
        "applied_at": meta.get("applied_at"),
        "tier": tiers.match_tier(_num(meta.get("anzsco_224712_score")), _num(meta.get("fit_224712_score"))),
    }


def _jev():
    """jev_scorer imports typesafe_sdk at module level; the register must still work without it."""
    try:
        import jev_scorer
    except ImportError:
        return None
    return jev_scorer


def evidence_of(meta: dict) -> Optional[dict]:
    raw = meta.get("jev_answers")
    js = _jev()
    if not raw or js is None:
        return None
    try:
        answers = json.loads(raw) if isinstance(raw, str) else dict(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    t = js.NOUL_YES

    def crit(key: str, question: str) -> dict:
        p = _num(answers.get(key))
        return {"id": key, "p": p, "question": question, "met": p is not None and p >= t}

    family = answers.get("family")
    family = family if isinstance(family, str) else None
    return {
        "threshold": t,
        "min_core": js.MIN_CORE,
        "core": [crit(f"anzsco_{k}", q[0]) for k, q in js.ANZSCO_CORE.items()],
        "context": [crit(f"anzsco_{k}", q[0]) for k, q in js.ANZSCO_CONTEXT.items()],
        "disqualifiers": [crit(k, q[0]) for k, q in js.DISQUALIFIERS.items()],
        "family": family,
        "family_allowed": None if family is None else family in js.ALLOWED_FAMILIES,
        "fit_level": _num(answers.get("fit")),
    }


def history_of(r: dict) -> list[dict]:
    meta = r.get("metadata") or {}
    events: list[dict] = [{"at": r.get("first_seen_at") or "", "event": "first_seen", "source": "logged"}]
    logged = meta.get("status_history") or []
    for h in logged:
        events.append({"at": h.get("at", ""), "event": "status", "from_status": h.get("from"),
                       "to_status": h.get("to"), "forced": h.get("force"), "by": h.get("by"),
                       "source": "logged"})
    for key, event in (("applied_at", "applied"), ("interview_at", "interview"), ("rejected_at", "rejected")):
        if meta.get(key):
            events.append({"at": meta[key], "event": event, "source": "stamp"})
    if not logged and meta.get("status_changed_at"):
        events.append({"at": meta["status_changed_at"], "event": "status", "to_status": r["status"], "source": "stamp"})
    events.append({"at": r.get("last_seen_at") or "", "event": "last_seen", "source": "logged"})
    return sorted((e for e in events if e["at"]), key=lambda e: e["at"])



META = "json_extract(metadata_json, '$.{}')"
LANE_SQL = f"COALESCE(NULLIF({META.format('lane')}, ''), {META.format('score_lane')})"
SORTS = {
    "first_seen_at": "first_seen_at",
    "last_seen_at": "last_seen_at",
    "title": "lower(title)",
    "company": "lower(company)",
    "status": "status",
    "cluster": "cluster",
    "anzsco_score": f"CAST({META.format('anzsco_224712_score')} AS REAL)",
    "fit_score": f"CAST({META.format('fit_224712_score')} AS REAL)",
    "jev_decision": META.format("jev_decision"),
    "lane": LANE_SQL,
    "search_mode": META.format("search_mode"),
    "applied_at": META.format("applied_at"),
}
TIER_SQL = tiers.tier_sql(SORTS["anzsco_score"], SORTS["fit_score"])
SORTS["tier"] = tiers.rank_sql(TIER_SQL)
SortKey = Literal[
    "first_seen_at", "last_seen_at", "title", "company", "status", "cluster",
    "anzsco_score", "fit_score", "jev_decision", "lane", "search_mode", "applied_at", "tier",
]


class Filters(BaseModel):
    status: list[str] = []
    board: list[str] = []
    lane: list[str] = []
    category: list[str] = []
    decision: list[str] = []
    q: Optional[str] = None
    fs: Optional[Literal["yes", "no", "unknown"]] = None
    min_anzsco: Optional[float] = None
    max_anzsco: Optional[float] = None
    min_fit: Optional[float] = None
    max_fit: Optional[float] = None
    days: Optional[int] = None
    locked: Optional[bool] = None
    tier: list[tiers.Tier] = []
    flag: list[FlagKind] = []


def _in(column: str, values: list[str], args: list) -> str:
    args.extend(values)
    return f"{column} IN ({','.join('?' * len(values))})"


def where_sql(f: Filters) -> tuple[str, list]:
    parts: list[str] = []
    args: list = []
    if f.status:
        parts.append(_in("status", [normalize_status(s) for s in f.status], args))
    if f.board:
        parts.append(_in("cluster", f.board, args))
    if f.lane:
        parts.append(_in(LANE_SQL, f.lane, args))
    if f.category:
        parts.append(_in(META.format("search_mode"), f.category, args))
    if f.decision:
        named = [d for d in f.decision if d != "none"]
        clause = [_in(f"lower({META.format('jev_decision')})", named, args)] if named else []
        if "none" in f.decision:
            clause.append(f"IFNULL({META.format('jev_decision')}, '') = ''")
        parts.append("(" + " OR ".join(clause) + ")")
    if f.q and f.q.strip():
        needle = f"%{f.q.strip().lower()}%"
        parts.append("(lower(IFNULL(title,'')) LIKE ? OR lower(IFNULL(company,'')) LIKE ?"
                     " OR lower(IFNULL(ref_id,'')) LIKE ? OR lower(IFNULL(description,'')) LIKE ?)")
        args.extend([needle] * 4)
    if f.fs == "yes":
        parts.append("is_financial_services = 1")
    elif f.fs == "no":
        parts.append("is_financial_services = 0")
    elif f.fs == "unknown":
        parts.append("is_financial_services IS NULL")
    for value, expr, op in ((f.min_anzsco, SORTS["anzsco_score"], ">="), (f.max_anzsco, SORTS["anzsco_score"], "<="),
                            (f.min_fit, SORTS["fit_score"], ">="), (f.max_fit, SORTS["fit_score"], "<=")):
        if value is not None:
            parts.append(f"{expr} {op} ?")
            args.append(value)
    if f.days and f.days > 0:
        parts.append("first_seen_at >= ?")
        args.append(datetime.fromtimestamp(time.time() - f.days * 86400, timezone.utc).isoformat())
    if f.tier:
        parts.append(_in(TIER_SQL, list(f.tier), args))
    if f.flag:
        parts.append(f"ref_id IN (SELECT ref_id FROM job_flags WHERE {_in('flag', list(f.flag), args)})")
    if f.locked is not None:
        locked = sorted(PROTECTED_STATUSES | SEMI_PROTECTED_STATUSES)
        clause = _in("status", locked, args)
        parts.append(clause if f.locked else f"NOT {clause}")
    return (" WHERE " + " AND ".join(parts)) if parts else "", args


def _has_flags(conn: sqlite3.Connection) -> bool:
    """A database from before run health has no job_flags table. Reads do not create it."""
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'job_flags'").fetchone() is not None


def select_rows(db: JobDB, f: Filters, sort: str = "first_seen_at", order: str = "desc",
                limit: Optional[int] = None, offset: int = 0) -> tuple[int, list[dict]]:
    if f.flag and not _has_flags(db.conn):
        return 0, []
    where, args = where_sql(f)
    total = db.conn.execute(f"SELECT COUNT(*) FROM jobs{where}", args).fetchone()[0]
    direction = "ASC" if order == "asc" else "DESC"
    then = (f"IFNULL({SORTS['anzsco_score']}, 0) + IFNULL({SORTS['fit_score']}, 0) {direction}, "
            if sort == "tier" else "")
    sql = f"SELECT * FROM jobs{where} ORDER BY {SORTS[sort]} IS NULL, {SORTS[sort]} {direction}, {then}base_url, ref_id"
    page_args = list(args)
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        page_args += [limit, offset]
    rows = [JobDB._row_to_dict(r) for r in db.conn.execute(sql, page_args)]
    return int(total), rows


def filters_dep(
    status: list[str] = Query([]), board: list[str] = Query([]), lane: list[str] = Query([]),
    category: list[str] = Query([]), decision: list[str] = Query([]), q: Optional[str] = None,
    fs: Optional[Literal["yes", "no", "unknown"]] = None, min_anzsco: Optional[float] = None,
    max_anzsco: Optional[float] = None, min_fit: Optional[float] = None, max_fit: Optional[float] = None,
    days: Optional[int] = None, locked: Optional[bool] = None, tier: list[tiers.Tier] = Query([]),
    flag: list[FlagKind] = Query([]),
) -> Filters:
    try:
        [normalize_status(s) for s in status]
    except ValueError as e:
        raise HTTPException(422, str(e))
    return Filters(status=status, board=board, lane=lane, category=category, decision=decision, q=q, fs=fs,
                   min_anzsco=min_anzsco, max_anzsco=max_anzsco, min_fit=min_fit, max_fit=max_fit,
                   days=days, locked=locked, tier=tier, flag=flag)



@app.get("/api/health")
def health():
    return {"ok": True}


def _distinct(db: JobDB, expr: str) -> list[str]:
    rows = db.conn.execute(f"SELECT DISTINCT {expr} AS v FROM jobs WHERE IFNULL({expr}, '') <> '' ORDER BY v")
    return [r["v"] for r in rows]


@app.get("/api/meta", response_model=Meta)
def meta():
    js = _jev()
    db = _db()
    try:
        return Meta(
            api_version=API_VERSION,
            tiers=TierMeta(high=tiers.TIER_HIGH, mid=tiers.TIER_MID),
            statuses=list(CANONICAL_STATUSES),
            protected=sorted(PROTECTED_STATUSES),
            semi_protected=sorted(SEMI_PROTECTED_STATUSES),
            allowed_forward={k: sorted(v) for k, v in ALLOWED_FORWARD.items()},
            user_forward={k: sorted(v) for k, v in USER_FORWARD.items()},
            boards=sorted(set(BOARDS) | set(_distinct(db, "cluster"))),
            lanes=_distinct(db, LANE_SQL),
            categories=_distinct(db, META.format("search_mode")),
            run_categories=list(orchestrator.CATEGORIES),
            no_reply_after_days=NO_REPLY_AFTER_DAYS,
            jev=JevMeta(threshold=js.NOUL_YES if js else 0.55, min_core=js.MIN_CORE if js else 2,
                        model=js.MODEL if js else None, allowed_families=sorted(js.ALLOWED_FAMILIES) if js else []),
            db_path=str(resolve_db_path()),
        )
    finally:
        db.close()


class StatusCount(BaseModel):
    status: str
    count: int


class StatusCounts(BaseModel):
    """Every status in the database with its job count. The counts always add up to total."""
    total: int
    statuses: list[StatusCount]


class JdMissing(BaseModel):
    """Ads with no usable description (under job_db.MIN_JD_CHARS characters). pending ads are fetched again by the next
    scrape session; gave_up ads reached the attempt cap or have no fetcher, and need a manual look."""
    missing: int
    pending: int
    gave_up: int
    by_source: dict[str, int]
    by_error: dict[str, int]


@app.get("/api/jd-missing", response_model=JdMissing)
def jd_missing():
    db = _db()
    try:
        return JdMissing(**db.jd_summary())
    finally:
        db.close()


@app.get("/api/status-counts", response_model=StatusCounts)
def status_counts():
    db = _db()
    try:
        total = int(db.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
        rows = db.conn.execute(
            "SELECT IFNULL(NULLIF(status, ''), '(no status)') AS s, COUNT(*) AS n FROM jobs GROUP BY s ORDER BY n DESC, s"
        ).fetchall()
    finally:
        db.close()
    return StatusCounts(total=total, statuses=[StatusCount(status=str(r[0]), count=int(r[1])) for r in rows])


@app.get("/api/counts")
def counts():
    db = _db()
    try:
        return db.status_counts()
    finally:
        db.close()


def _group(db: JobDB, expr: str) -> dict[str, int]:
    rows = db.conn.execute(f"SELECT IFNULL(NULLIF({expr}, ''), '(none)') AS k, COUNT(*) AS n FROM jobs GROUP BY k")
    return {r["k"]: int(r["n"]) for r in rows}


@app.get("/api/facets", response_model=Facets)
def facets():
    db = _db()
    try:
        return Facets(
            total=db.count_jobs(),
            by_status=db.status_counts(),
            by_board=_group(db, "cluster"),
            by_lane=_group(db, LANE_SQL),
            by_category=_group(db, META.format("search_mode")),
            by_decision=_group(db, f"lower({META.format('jev_decision')})"),
            by_tier={t: 0 for t in tiers.TIERS} | _group(db, TIER_SQL),
            by_flag=_by_flag(db),
            tier_by_status=_tier_by_status(db),
            work_queue=_work_queue(db),
        )
    finally:
        db.close()


FLAG_KINDS: tuple[str, ...] = ("near_threshold", "fs_disagree", "contradiction")


def _by_flag(db: JobDB) -> dict[str, int]:
    out = {k: 0 for k in FLAG_KINDS}
    if not _has_flags(db.conn):
        return out
    rows = db.conn.execute("SELECT f.flag, COUNT(DISTINCT j.base_url || char(31) || j.ref_id) FROM job_flags f "
                           "JOIN jobs j ON j.ref_id = f.ref_id GROUP BY f.flag")
    return out | {str(r[0]): int(r[1]) for r in rows}


def _tier_by_status(db: JobDB) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for s, t, n in db.conn.execute(f"SELECT status, {TIER_SQL} AS t, COUNT(*) FROM jobs GROUP BY status, t"):
        out.setdefault(str(s or "(no status)"), {k: 0 for k in tiers.TIERS})[str(t)] = int(n)
    return out


def follow_up_due(r: dict, now: datetime) -> bool:
    """Your follow-up date wins when set (due on or after that day). Else FOLLOW_UP_AFTER_DAYS after applied_at_of."""
    on = (r.get("metadata") or {}).get("follow_up_on")
    if on:
        try:
            return now.date() >= date.fromisoformat(on)
        except ValueError:
            pass
    a = applied_at_of(r)[0]
    return a is not None and (now - a).days >= FOLLOW_UP_AFTER_DAYS


def _work_queue(db: JobDB) -> WorkQueue:
    def count(sql: str, args: tuple = ()) -> int:
        return int(db.conn.execute(sql, args).fetchone()[0])
    now = datetime.now(timezone.utc)
    _, applied_rows = select_rows(db, Filters(status=[STATUS_APPLIED]))
    follow_up = sum(1 for r in applied_rows if follow_up_due(r, now))
    borderline = count("SELECT COUNT(*) FROM jobs WHERE status = ? AND ref_id IN "
                       "(SELECT ref_id FROM job_flags WHERE flag = 'near_threshold')", (STATUS_REVIEWED,)) \
        if _has_flags(db.conn) else 0
    return WorkQueue(
        decide=count("SELECT COUNT(*) FROM jobs WHERE status = ?", (STATUS_REVIEWED,)),
        decide_borderline=borderline,
        triage=count("SELECT COUNT(*) FROM jobs WHERE status = ?", (STATUS_NEW,)),
        follow_up=follow_up,
        interview=count("SELECT COUNT(*) FROM jobs WHERE status = ?", (STATUS_INTERVIEW,)),
    )


def _page(f: Filters, sort: str, order: str, limit: int, offset: int) -> JobPage:
    db = _db()
    try:
        if f.flag and not _has_flags(db.conn):
            return JobPage(total=0, offset=offset, limit=limit, rows=[], tier_counts={t: 0 for t in tiers.TIERS})
        total, rows = select_rows(db, f, sort, order, limit, offset)
        where, args = where_sql(f.model_copy(update={"tier": []}))
        counts = {t: 0 for t in tiers.TIERS} | {
            r[0]: int(r[1]) for r in db.conn.execute(f"SELECT {TIER_SQL} AS t, COUNT(*) FROM jobs{where} GROUP BY t", args)}
    finally:
        db.close()
    return JobPage(total=total, offset=offset, limit=limit, rows=_with_flags(db_rows=rows), tier_counts=counts)


def _with_flags(db_rows: list[dict]) -> list[JobRow]:
    db = _db()
    try:
        flags = run_health.flags_for(db.conn, sorted({str(r["ref_id"]) for r in db_rows}))
    finally:
        db.close()
    return [JobRow(**to_row(r), flags=flags.get(str(r["ref_id"]), [])) for r in db_rows]


@app.get("/api/jobs", response_model=None)
def jobs(
    v: int = 1,
    sort: SortKey = "first_seen_at",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(500, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    f: Filters = Depends(filters_dep),
):
    """v=1 (default) keeps the old array shape. v=2 is the same as GET /api/jobs/v2."""
    if v >= 2:
        return _page(f, sort, order, limit, offset)
    db = _db()
    try:
        _, rows = select_rows(db, f, sort, order, limit, offset)
    finally:
        db.close()
    return [{**to_row(r), "description": (r.get("description") or "")[:4000]} for r in rows]


@app.get("/api/jobs/v2", response_model=JobPage)
def jobs_v2(
    sort: SortKey = "first_seen_at",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(50, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    f: Filters = Depends(filters_dep),
):
    """The register page: server-side filter, sort and pagination over every row."""
    return _page(f, sort, order, limit, offset)


@app.get("/api/job", response_model=JobDetail)
def job(base_url: str, ref_id: str):
    db = _db()
    try:
        r = db.get(base_url, ref_id)
    finally:
        db.close()
    if r is None:
        raise HTTPException(404, f"no job {ref_id}")
    meta = r.get("metadata") or {}
    return JobDetail(
        **to_row(r),
        flags=_with_flags([r])[0].flags,
        description=r.get("description") or "",
        fit_evidence=meta.get("fit_224712_evidence") or None,
        financial_services_source=meta.get("financial_services_source") or None,
        jev_model=meta.get("jev_model") or None,
        evidence=evidence_of(meta),
        history=history_of(r),
        metadata=meta,
    )


def _csv(rows: list[dict]) -> Response:
    cols = ["status", "anzsco_score", "fit_score", "jev_decision", "title", "company", "location", "cluster",
            "lane", "keyword", "search_mode", "is_financial_services", "ref_id", "base_url", "link",
            "first_seen_at", "last_seen_at", "applied_at", "jev_reason", "description"]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({**to_row(r), "description": r.get("description") or ""})
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="jobs_{stamp}.csv"'})


@app.get("/api/export.csv", response_class=Response)
def export_filtered(sort: SortKey = "first_seen_at", order: Literal["asc", "desc"] = "desc",
                    f: Filters = Depends(filters_dep)):
    db = _db()
    try:
        _, rows = select_rows(db, f, sort, order)
    finally:
        db.close()
    return _csv(rows)


class ExportBody(BaseModel):
    items: list[JobKey] = Field(max_length=5000)


@app.post("/api/export.csv", response_class=Response)
def export_selected(body: ExportBody):
    db = _db()
    try:
        rows = [r for k in body.items if (r := db.get(k.base_url, k.ref_id))]
    finally:
        db.close()
    return _csv(rows)


def _buckets(counter: Counter, sort_by_key: bool = False) -> list[Bucket]:
    items = sorted(counter.items()) if sort_by_key else counter.most_common()
    return [Bucket(key=str(k), n=n) for k, n in items]


def follow_up_of(status: str, days: Optional[int]) -> str:
    if status == STATUS_APPLIED and days is not None and days >= 14:
        return "overdue 14d+"
    if status == STATUS_APPLIED and days is not None and days >= 7:
        return "check 7d+"
    if status == "Interview":
        return "live"
    if status == "Rejected":
        return "closed"
    return "ok"


@app.get("/api/analytics", response_model=Analytics)
def analytics(
    status: list[str] = Query([]), board: list[str] = Query([]), lane: list[str] = Query([]),
    days: Optional[int] = None,
):
    f = Filters(status=status, board=board, lane=lane, days=days)
    db = _db()
    try:
        total, rows = select_rows(db, f)
    finally:
        db.close()
    now = datetime.now(timezone.utc)
    totals = Counter(r["status"] for r in rows)
    tracker, due = [], 0
    for r in rows:
        if r["status"] not in TRACKED:
            continue
        applied, stamp = applied_at_of(r)
        days_open = (now - applied).days if applied else None
        if r["status"] == STATUS_APPLIED and days_open is not None and days_open > NO_REPLY_AFTER_DAYS:
            due += 1
        tracker.append(TrackerRow(
            base_url=r["base_url"], ref_id=r["ref_id"], status=r["status"], title=r.get("title") or "",
            company=r.get("company") or "", cluster=r.get("cluster") or "", link=r.get("link") or "",
            days_open=days_open, applied_at=applied.isoformat() if applied else None, stamp=stamp,
            follow_up=follow_up_of(r["status"], days_open),
            overdue=follow_up_of(r["status"], days_open) == "overdue 14d+",
            follow_up_on=(r.get("metadata") or {}).get("follow_up_on"),
            follow_up_note=(r.get("metadata") or {}).get("follow_up_note"),
            followed_up_at=(r.get("metadata") or {}).get("followed_up_at"),
        ))
    tracker.sort(key=lambda t: (t.follow_up != "overdue 14d+", t.status, -(t.days_open or -1)))
    shaped = [to_row(r) for r in rows]
    return Analytics(
        total=total,
        totals=dict(totals),
        live=sum(totals.get(s, 0) for s in LIVE_STATUSES),
        no_reply_due=due,
        overdue=sum(1 for t in tracker if t.follow_up == "overdue 14d+"),
        by_status=_buckets(totals),
        by_board=_buckets(Counter(r["cluster"] for r in shaped)),
        by_lane=_buckets(Counter(r["lane"] or "(none)" for r in shaped)),
        by_keyword=_buckets(Counter(r["keyword"] or "(none)" for r in shaped)),
        by_month=_buckets(Counter((r["first_seen_at"] or "")[:7] for r in shaped if r["first_seen_at"]), True),
        funnel=Funnel(
            total=total,
            scored=sum(1 for r in shaped if r["jev_decision"] in ("accept", "reject")),
            accepted=sum(1 for r in shaped if r["jev_decision"] == "accept"),
            applied=sum(1 for r in shaped if r["status"] in TRACKED),
            interview=sum(1 for r in rows if impact_metrics.applied(r) and impact_metrics.reached_interview(r)),
        ),
        impact=Impact(**impact_metrics.impact(rows, now)),
        conversion=Conversion(**impact_metrics.conversion(rows)),
        attention=Attention(**impact_metrics.attention(rows, now)),
        tracker=tracker,
    )



@app.post("/api/status")
def set_status(body: StatusBody):
    db = _db()
    try:
        if normalize_status(body.status) == STATUS_IN_QUEUE:
            raise ValueError("Use the Add to queue button: it also writes the apply desk queue.")
        row = db.get(body.base_url, body.ref_id)
        db.set_status(body.base_url, body.ref_id, body.status, force=body.force, by=BY_USER)
        if normalize_status(body.status) == STATUS_APPLIED:
            _stamp_desk(db, body.base_url, body.ref_id)
        if row and row.get("status") == STATUS_IN_QUEUE:
            apply_desk.dequeue(apply_desk.make_uid(body.base_url, body.ref_id))
        return {"ok": True, "status": normalize_status(body.status)}
    except (ProtectedStatusError, StatusConflictError) as e:
        raise HTTPException(409, str(e))
    except KeyError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    finally:
        db.close()


ALLOWED_TO_QUEUE = {"New", "Watch", "Apply", "Pending Review"}


def _desk_sync(db: JobDB) -> int:
    """Jobs that Claude Code marked done leave In queue for Apply. Applied stays your manual move."""
    moved = 0
    for uid in apply_desk.finished_uids():
        row = apply_desk.find_row(uid)
        job = db.get(row["base_url"], row["ref_id"]) if row else None
        if job and job.get("status") == STATUS_IN_QUEUE:
            db.leave_queue(row["base_url"], row["ref_id"], to=STATUS_APPLY)
            moved += 1
    return moved


def _stamp_desk(db: JobDB, base_url: str, ref_id: str) -> None:
    """When you mark a job Applied, keep which files you sent: names and SHA-256 hashes (read from out/ or Old/)."""
    import hashlib
    uid = apply_desk.make_uid(base_url, ref_id)
    st = apply_desk.status(uid)
    if not st["files"]:
        return
    folder = apply_desk.desk_dir() / "out" / uid
    if not folder.is_dir():
        done = apply_desk._done_dir(uid)
        folder = (done / "out") if done else folder
    hashes = {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in st["files"] if (folder / n).is_file()}
    db.merge_metadata(base_url, ref_id, {"apply_desk": {"uid": uid, "files": hashes,
                                                         "stamped_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}})


@app.get("/api/apply-desk", response_model=DeskStatus)
def apply_desk_status(base_url: str, ref_id: str):
    """The queue state and output files of one job. Read only: the app never writes out/ or Old/."""
    return DeskStatus(**apply_desk.status(apply_desk.make_uid(base_url, ref_id)))


@app.post("/api/apply-desk/sync")
def apply_desk_sync():
    """Move jobs that Claude Code finished from In queue to Apply. The drawer calls it on open."""
    db = _db()
    try:
        return {"moved": _desk_sync(db)}
    finally:
        db.close()


@app.post("/api/apply-desk/queue", response_model=DeskStatus)
def apply_desk_enqueue(body: DeskQueueBody):
    """Add a job to the apply desk queue and set it In queue. Claude Code does the writing."""
    db = _db()
    try:
        job = db.get(body.base_url, body.ref_id)
        if job is None:
            raise HTTPException(404, f"no job {body.ref_id}")
        if job["status"] not in ALLOWED_TO_QUEUE and job["status"] != STATUS_IN_QUEUE:
            raise HTTPException(409, f"A job in status {job['status']} cannot be queued.")
        try:
            uid, added = apply_desk.enqueue(job, body.recipient)
        except ValueError as e:
            raise HTTPException(422, str(e))
        if added and job["status"] != STATUS_IN_QUEUE:
            try:
                db.set_status(body.base_url, body.ref_id, STATUS_IN_QUEUE, by=BY_USER)
            except (ProtectedStatusError, StatusConflictError) as e:
                apply_desk.dequeue(uid)
                raise HTTPException(409, str(e))
        return DeskStatus(**apply_desk.status(uid))
    finally:
        db.close()


@app.delete("/api/apply-desk/queue", response_model=DeskStatus)
def apply_desk_dequeue(base_url: str, ref_id: str):
    """Take a job out of the queue before Claude Code starts it. The job returns to its earlier status."""
    uid = apply_desk.make_uid(base_url, ref_id)
    if not apply_desk.dequeue(uid):
        raise HTTPException(409, "Claude Code has started this job, or it is not queued.")
    db = _db()
    try:
        job = db.get(base_url, ref_id)
        if job and job["status"] == STATUS_IN_QUEUE:
            db.leave_queue(base_url, ref_id)
    finally:
        db.close()
    return DeskStatus(**apply_desk.status(uid))


@app.post("/api/follow-up")
def set_follow_up(body: FollowUpBody):
    """Set or clear your follow-up date and note on a job. It does not change the status or pass a lock."""
    db = _db()
    try:
        return {"ok": True, **db.set_follow_up(body.base_url, body.ref_id, body.follow_up_on, body.note, body.followed_up)}
    except KeyError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    finally:
        db.close()


@app.post("/api/status/bulk", response_model=BulkStatusResult)
def set_status_bulk(body: BulkStatusBody):
    db = _db()
    try:
        if normalize_status(body.status) == STATUS_IN_QUEUE:
            raise HTTPException(422, "Use the Add to queue button: it also writes the apply desk queue.")
        expected = {(k.base_url, k.ref_id): k.expected_status for k in body.items if k.expected_status}
        return db.set_status_bulk([(k.base_url, k.ref_id) for k in body.items], body.status, body.unlock, expected,
                                  by=BY_USER)
    finally:
        db.close()


@app.post("/api/intake", response_model=IntakeResult)
def intake(body: IntakeBody):
    """Fetch each pasted job link, register it, score it with JEV and return a recommendation per link."""
    urls = url_intake.split_urls(body.urls)
    if not urls:
        raise HTTPException(422, "Enter at least one job link.")
    if len(urls) > url_intake.MAX_URLS:
        raise HTTPException(422, f"Enter at most {url_intake.MAX_URLS} links at a time.")
    try:
        client = jev_scorer._client()
    except (SystemExit, ImportError):
        client = None
    db = _db()
    try:
        items = [url_intake.process(db, url, client) for url in urls]
    finally:
        db.close()
    return IntakeResult(items=[IntakeItem(**item) for item in items], scoring=client is not None)


@app.post("/api/maintenance/promote-no-reply", response_model=PromoteResult)
def promote_no_reply():
    db = _db()
    try:
        keys = db.promote_no_reply()
    finally:
        db.close()
    return PromoteResult(promoted=len(keys), keys=keys)



def _store(reap: bool = False) -> orchestrator.RunStore:
    """reap=True first marks runs whose owner process is gone as failed (orchestrator.reap_interrupted)."""
    store = orchestrator.RunStore(resolve_db_path())
    if reap:
        orchestrator.reap_interrupted(store)
    return store


def _detached() -> dict:
    """Popen options that keep the run out of the API's console and process group.

    On Windows a Ctrl+C in the API's console, or a uvicorn --reload restart (which sends CTRL_C_EVENT),
    reaches every process attached to that console. A new process group with no console window keeps
    the run alive when the API stops. start_new_session does the same on POSIX and is ignored on Windows.
    """
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def _inside_root(rel: Optional[str]) -> Optional[Path]:
    """A log the API may read: under logs/, or under the run log folder next to the database."""
    if not rel:
        return None
    path = (ROOT / rel).resolve()
    allowed = (LOG_DIR.resolve(), runlog.log_dir(resolve_db_path()).resolve())
    return path if any(path.is_relative_to(a) for a in allowed) and path.is_file() else None


def _scorer_progress() -> dict:
    try:
        return json.loads(orchestrator.SCORER_PROGRESS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def run_out(run: orchestrator.Run, alive: bool) -> RunOut:
    d = run.detail or {}
    streams = {}
    for name, card in (d.get("streams") or {}).items():
        log = _inside_root(card.get("log"))
        prog = orchestrator.card_progress(log) if log and card.get("state") == "running" else {}
        streams[name] = Stream(
            state=card.get("state", "pending"), attempts=int(card.get("attempts") or 0),
            new_jobs=int(card.get("new_jobs") or 0), seconds=card.get("seconds"), log=card.get("log"),
            progress=StreamProgress(**{k: prog.get(k) for k in StreamProgress.model_fields}) if prog else None,
            found=card.get("found"), duplicates=card.get("duplicates"), database=card.get("database"),
        )
    scoring = d.get("scoring")
    if scoring is not None:
        scoring = Scoring(**{k: scoring.get(k) for k in Scoring.model_fields})
        if run.state == "scoring" and alive:
            prog = _scorer_progress()
            scoring.total = len(prog.get("packs") or []) or None
            scoring.scored = len(prog.get("completed") or [])
    return RunOut(
        run_id=run.run_id, state=run.state, owner_alive=alive, started_at=run.started_at,
        updated_at=run.updated_at, finished_at=run.finished_at or None, error=run.error or None,
        failed_step=d.get("failed_step"), options={k: v for k, v in run.options.items() if k != "db"},
        streams=streams, packs=list(d.get("packs") or []), packed_jobs=d.get("packed_jobs"), scoring=scoring,
        promoted_no_reply=d.get("promoted_no_reply"),
        status_before=d.get("status_before"), status_after=d.get("status_after"),
    )


@app.get("/api/runs", response_model=list[RunOut])
def runs(limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0),
         q: Optional[str] = Query(None, max_length=200, description="Words that must all be in the run id, state, type "
                                  "('scrape + score', 'score only') or start time (UTC or Sydney: 2026-10-26, 26/10, 26 Oct, 14:11)")):
    """Newest first. q filters every run, not only the newest page (run_search.py)."""
    store = _store(reap=True)
    try:
        live = orchestrator.live_run(store)
        if q and q.strip():
            rows = store.conn.execute("SELECT * FROM pipeline_runs ORDER BY started_at DESC, run_id DESC").fetchall()
            found = [r for r in map(orchestrator.Run.from_row, rows)
                     if run_search.matches(q, r.run_id, r.state, r.options, r.started_at)]
            latest = found[offset:offset + limit]
        else:
            latest = store.latest(limit + offset)[offset:]
        ids = [r.run_id for r in latest]
        sums, has_outcome = run_health.summaries(store.conn, ids), run_health.runs_with_outcome(store.conn, ids)
        return [_with_health(run_out(r, live is not None and r.run_id == live.run_id), sums, has_outcome)
                for r in latest]
    finally:
        store.close()


def _with_health(out: RunOut, sums: dict[str, dict[str, int]], has_outcome: set[str]) -> RunOut:
    """The run's own failure comes first (run_health.rollup). A failed run checked before run_outcome
    existed counts one more fail: its outcome."""
    s = dict(sums.get(out.run_id) or {})
    if out.state == "failed" and out.run_id not in has_outcome:
        s["fail"] = s.get("fail", 0) + 1
    health = run_health.rollup([sev for sev, n in s.items() if n], out.state)
    return out.model_copy(update={"health": health, "checks_warn": s.get("warn", 0), "checks_fail": s.get("fail", 0)})


def _health_of(store: orchestrator.RunStore, run_id: Optional[str]) -> RunHealth:
    rows = run_health.read_checks(store.conn, run_id) if run_id else []
    run = store.get(run_id) if run_id else None
    checks = [RunCheck(**{k: r[k] for k in RunCheck.model_fields}) for r in rows]
    if run is not None and run.state == "failed" and not any(c.check == "run_outcome" for c in checks):
        o = run_health.run_outcome(run.state, (run.detail or {}).get("failed_step"), run.error)
        checks.append(RunCheck(check=o.check, severity=o.severity, value=o.value, observed=o.observed,
                               threshold=o.threshold, detail=o.detail, created_at=run.finished_at or run.updated_at))
    order = {"fail": 0, "warn": 1, "ok": 2}
    checks.sort(key=lambda c: (order[c.severity], c.check))
    health = run_health.rollup([c.severity for c in checks], run.state if run else "")
    return RunHealth(run_id=run_id, health=health, checks=checks)


@app.get("/api/health/checks", response_model=RunHealth)
def health_checks():
    """The health of the newest finished run. The app shell health dot reads this.

    A run that failed before its checks were written still counts: it shows as failed, not as the
    last run that passed.
    """
    store = _store()
    try:
        row = store.conn.execute(
            f"SELECT run_id FROM pipeline_runs WHERE state IN ({','.join('?' * len(orchestrator.TERMINAL))}) "
            "ORDER BY started_at DESC, run_id DESC LIMIT 1", orchestrator.TERMINAL).fetchone()
        return _health_of(store, row[0] if row else run_health.latest_checked_run(store.conn))
    finally:
        store.close()


def _statuses_or_422(raw: Optional[list[str]]) -> list[str]:
    try:
        return orchestrator.parse_statuses(raw)
    except ValueError as error:
        raise HTTPException(422, str(error))


@app.get("/api/runs/pack-preview", response_model=PackPreview)
def pack_preview(statuses: Optional[list[str]] = Query(None), max_jobs: int = Query(0, ge=0)):
    """How many jobs a run with these statuses would pack now (orchestrator.pack_candidates)."""
    picked = _statuses_or_422(statuses)
    rows, total, waiting = orchestrator.pack_candidates(resolve_db_path(), picked, max_jobs)
    return PackPreview(statuses=picked, to_pack=len(rows), with_status=total, in_waiting_packs=waiting,
                       max_jobs=max_jobs, scorable=list(orchestrator.SCORE_STATUSES),
                       locked=sorted(orchestrator.LOCKED_STATUSES))


@app.get("/api/runs/live", response_model=Optional[RunOut])
def runs_live():
    store = _store(reap=True)
    try:
        live = orchestrator.live_run(store)
        return run_out(live, True) if live else None
    finally:
        store.close()


@app.get("/api/runs/{run_id}", response_model=RunOut)
def run_status(run_id: str):
    store = _store()
    try:
        run = store.get(run_id)
        live = orchestrator.live_run(store)
        sums, has_outcome = run_health.summaries(store.conn, [run_id]), run_health.runs_with_outcome(store.conn, [run_id])
    finally:
        store.close()
    if run is None:
        raise HTTPException(404, f"no run {run_id}")
    return _with_health(run_out(run, live is not None and live.run_id == run_id), sums, has_outcome)


@app.get("/api/runs/{run_id}/checks", response_model=RunHealth)
def run_checks(run_id: str):
    store = _store()
    try:
        if store.get(run_id) is None:
            raise HTTPException(404, f"no run {run_id}")
        return _health_of(store, run_id)
    finally:
        store.close()


def _launches() -> dict[str, str]:
    try:
        return json.loads(LAUNCHES.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


@app.get("/api/runs/{run_id}/log", response_model=LogTail)
def run_log(run_id: str, source: str = "main", lines: int = Query(80, ge=1, le=2000)):
    """source: "main" (the orchestrator output), "scoring", or a card name."""
    store = _store()
    try:
        run = store.get(run_id)
    finally:
        store.close()
    if run is None:
        raise HTTPException(404, f"no run {run_id}")
    d = run.detail or {}
    if source == "main":
        rel = _launches().get(run_id) or d.get("launch_log")
        if _inside_root(rel) is None and d.get("run_log"):
            rel = d.get("run_log")
    elif source == "scoring":
        rel = (d.get("scoring") or {}).get("log")
    else:
        rel = ((d.get("streams") or {}).get(source) or {}).get("log")
    path = _inside_root(rel)
    if path is None and source == "main":
        return LogTail(source=source, path=None, lines=full_log_text(run).splitlines()[-lines:])
    if path is None:
        return LogTail(source=source, path=rel, lines=[])
    tail = path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    return LogTail(source=source, path=rel, lines=[t for t in tail if not t.startswith("PROGRESS_JSON ")])


def _get_run(run_id: str) -> orchestrator.Run:
    store = _store()
    try:
        run = store.get(run_id)
    finally:
        store.close()
    if run is None:
        raise HTTPException(404, f"no run {run_id}")
    return run


@app.get("/api/runs/{run_id}/events", response_model=RunEvents)
def run_events(run_id: str):
    """What the run did, step by step, with counts (run_log.RunLog.event)."""
    run = _get_run(run_id)
    d = run.detail or {}
    conn = sqlite3.connect(str(resolve_db_path()), timeout=30)
    try:
        rows = runlog.events(conn, run_id)
    finally:
        conn.close()
    path = _inside_root(d.get("run_log"))
    return RunEvents(run_id=run_id, events=[RunEvent(**{k: r[k] for k in RunEvent.model_fields}) for r in rows],
                     status_before=d.get("status_before"), status_after=d.get("status_after"),
                     log_file=str(path) if path else None)


def full_log_text(run: orchestrator.Run) -> str:
    """The run log file. Without one (a run from before run logs), the run's events and every child log
    the run recorded (API console, cards, scorer), in step order. Redacted either way."""
    d = run.detail or {}
    path = _inside_root(d.get("run_log"))
    if path is not None:
        return runlog.redact(path.read_text(encoding="utf-8", errors="replace"))
    out = [f"Run {run.run_id}: {run.state}, started {run.started_at}, finished {run.finished_at or '-'}",
           "No run log file for this run; this is built from the logs it recorded."]
    conn = sqlite3.connect(str(resolve_db_path()), timeout=30)
    try:
        for e in runlog.events(conn, run.run_id):
            out.append(f"{e['ts']} [{e['step']}] {e['level'].upper()} {e['message']} {json.dumps(e['counts'], sort_keys=True)}")
    finally:
        conn.close()
    parts = [("main", _launches().get(run.run_id) or d.get("launch_log"))]
    parts += [(f"scrape: {name}", card.get("log")) for name, card in (d.get("streams") or {}).items()]
    parts.append(("score", (d.get("scoring") or {}).get("log")))
    for title, rel in parts:
        p = _inside_root(rel)
        if p is None:
            out.append(f"----- {title}: {rel or 'no log recorded'} (not found) -----")
            continue
        out.append(f"----- {title} ({rel}) -----")
        out += [t for t in p.read_text(encoding="utf-8", errors="replace").splitlines() if not t.startswith("PROGRESS_JSON ")]
    return runlog.redact("\n".join(out) + "\n")


@app.get("/api/runs/{run_id}/log/full", response_class=Response,
         responses={200: {"content": {"text/plain": {}}, "description": "The whole run log as text"}})
def run_log_full(run_id: str, download: bool = False):
    run = _get_run(run_id)
    headers = {"Content-Disposition": f'attachment; filename="run_{run_id}.log"'} if download else {}
    return Response(full_log_text(run), media_type="text/plain; charset=utf-8", headers=headers)


@app.get("/api/integrity", response_model=Integrity)
def integrity():
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    checks = [RunCheck(check=c.check, severity=c.severity, value=c.value, observed=c.observed, threshold=c.threshold,
                       detail=c.detail, created_at=now) for c in run_health.integrity(resolve_db_path(), root=ROOT)]
    return Integrity(health=run_health.worst(checks) if checks else None, checks=checks)


def _launch(args: list[str]) -> RunStarted:
    """Start pipeline.py in its own session (like app.py) and wait briefly for it to claim a run row."""
    store = _store()
    try:
        live = orchestrator.live_run(store)
        if live:
            raise HTTPException(409, f"run {live.run_id} is still {live.state}")
    finally:
        store.close()
    LOG_DIR.mkdir(exist_ok=True)
    log = LOG_DIR / f"api_{args[0]}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.log"
    rel = str(log.relative_to(ROOT))
    db_args = ["--db", str(resolve_db_path())]
    with log.open("ab") as fh:
        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "pipeline.py"), *db_args, *args], cwd=str(ROOT),
            stdout=fh, stderr=subprocess.STDOUT, **_detached(),
            env={**os.environ, "PYTHONUNBUFFERED": "1", "JOB_LAUNCH_LOG": rel},
        )
    run_id = None
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and run_id is None:
        time.sleep(0.2)
        store = _store()
        try:
            for r in store.latest(5):
                if r.pid == proc.pid or (r.detail or {}).get("launch_log") == rel:
                    run_id = r.run_id
        finally:
            store.close()
        if proc.poll() is not None and run_id is None:
            break
    if run_id:
        index = _launches()
        index[run_id] = rel
        LAUNCHES.write_text(json.dumps(index, indent=1), encoding="utf-8")
    return RunStarted(run_id=run_id, log=rel)


@app.post("/api/runs", response_model=RunStarted, status_code=202)
def start_run(body: RunStartBody):
    if body.categories is not None:
        unknown = [c for c in body.categories if c not in orchestrator.CATEGORIES]
        if unknown:
            raise HTTPException(422, f"unknown categories {unknown}; use {list(orchestrator.CATEGORIES)}")
        if body.mode == "run-all" and not body.categories:
            raise HTTPException(422, "pick at least one category, or use mode auto-score")
    statuses = _statuses_or_422(body.statuses) if body.statuses is not None else None
    if body.statuses is not None and not body.statuses:
        raise HTTPException(422, f"pick at least one status: {', '.join(orchestrator.SCORE_STATUSES)}")
    args = [body.mode, "--limit", str(body.limit), "--parallel", str(body.parallel)]
    if statuses:
        args += ["--statuses", ",".join(statuses)]
    if body.max_queries:
        args += ["--max-queries", str(body.max_queries)]
    if body.max_jobs:
        args += ["--max-jobs", str(body.max_jobs)]
    if body.mode == "run-all" and body.categories is not None:
        args += ["--categories", ",".join(body.categories)]
    return _launch(args)


@app.post("/api/runs/{run_id}/resume", response_model=RunStarted, status_code=202)
def resume_run(run_id: str):
    store = _store()
    try:
        run = store.get(run_id)
    finally:
        store.close()
    if run is None:
        raise HTTPException(404, f"no run {run_id}")
    if run.state == "done":
        raise HTTPException(409, f"run {run_id} is already done")
    mode = "auto-score" if not run.options.get("categories") else "run-all"
    return _launch([mode, "--resume", run_id])


@app.post("/api/auto-score")
def auto_score():
    """Kept synchronous. New clients use POST /api/runs with mode auto-score."""
    proc = subprocess.run(
        [sys.executable, str(ROOT / "pipeline.py"), "auto-score"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    return {
        "ok": proc.returncode == 0,
        "code": proc.returncode,
        "log": (proc.stdout or "") + (proc.stderr or ""),
    }



def _mean(values: list) -> Optional[float]:
    nums = [v for v in values if isinstance(v, (int, float))]
    return round(sum(nums) / len(nums), 4) if nums else None


@app.get("/api/scoring", response_model=ScoringOverview)
def scoring():
    import jev_key

    js = _jev()
    problems = orchestrator.scorer_preflight()
    eval_runs = []
    for path in sorted((ROOT / "eval" / "jev" / "runs").glob("*/metrics.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        splits = {}
        for split, m in data.items():
            if not isinstance(m, dict):
                continue
            per_run = m.get("per_run") or []
            splits[split] = EvalSplit(
                jobs=m.get("jobs"), precision=_mean([p.get("precision") for p in per_run]),
                recall=_mean([p.get("recall") for p in per_run]), flip_rate=m.get("flip_rate"),
                fit_spearman=m.get("fit_spearman"), fs_accuracy=m.get("fs_accuracy"),
                latency_median_s=m.get("latency_median_s"),
            )
        eval_runs.append(EvalRun(name=path.parent.name, splits=splits))
    return ScoringOverview(
        preflight=Preflight(
            ok=not problems, problems=problems, key_loaded=bool(os.environ.get(jev_key.ENV)),
            waiting_packs=len(orchestrator._waiting_packs()) if orchestrator.PACK_DIR.exists() else 0,
            threshold=js.NOUL_YES if js else 0.55, min_core=js.MIN_CORE if js else 2,
        ),
        eval_runs=eval_runs,
        reports=sorted(p.name for p in (ROOT / "docs" / "reports").glob("*.md")),
    )



def _db_copy() -> Path:
    fd, name = tempfile.mkstemp(suffix=".sqlite", prefix="jobs_dryrun_")
    os.close(fd)
    src = sqlite3.connect(resolve_db_path())
    dst = sqlite3.connect(name)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    return Path(name)


@app.post("/api/import/fit-csv", response_model=ImportResult)
async def import_fit_csv(files: list[UploadFile] = File(...), unlock_live: bool = Form(False),
                         dry_run: bool = Form(True)):
    payload = [(f.filename or "csv", await f.read()) for f in files]
    path = _db_copy() if dry_run else resolve_db_path()
    db = JobDB(path)
    try:
        out = apply_fit_csvs(db, payload, unlock_live=unlock_live)
    finally:
        db.close()
        if dry_run:
            path.unlink(missing_ok=True)
    return ImportResult(dry_run=dry_run, counts=out["counts"], log=out["log"])


@app.post("/api/import/scores-json", response_model=ScoresImportResult)
def import_scores_json(body: ScoresImportBody):
    path = _db_copy() if body.dry_run else resolve_db_path()
    fd, scores = tempfile.mkstemp(suffix=".json", prefix="scores_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(body.items, fh)
    try:
        cmd = [sys.executable, str(ROOT / "import_scores.py"), scores, "--db", str(path)]
        if body.apply_status:
            cmd.append("--apply-status")
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    finally:
        os.unlink(scores)
        if body.dry_run:
            path.unlink(missing_ok=True)
    return ScoresImportResult(dry_run=body.dry_run, code=proc.returncode, log=(proc.stdout or "") + (proc.stderr or ""))




NOUL_YES_DEFAULT = 0.55
ALLOWED_FAMILIES_DEFAULT = {"methods_process_improvement", "operations_business_analysis"}


def _call_filters(run_id: Optional[str], ref_id: Optional[str], base_url: Optional[str], kind: list[CallKind],
                  decision: list[CallDecision], tier: list[tiers.Tier], error: Optional[str],
                  since: Optional[str], until: Optional[str]) -> dict:
    err: Any = None
    if error == "any":
        err = True
    elif error == "none":
        err = False
    elif error:
        err = error
    return {"run_id": run_id, "ref_id": ref_id, "base_url": base_url, "call_kind": kind, "decision": decision,
            "tier": tier, "error": err, "since": since, "until": until}


@app.get("/api/jev/calls", response_model=JevCallPage)
def jev_call_list(
    run_id: Optional[str] = None, ref_id: Optional[str] = None, base_url: Optional[str] = None,
    kind: list[CallKind] = Query([]), decision: list[CallDecision] = Query([]), tier: list[tiers.Tier] = Query([]),
    error: Optional[Literal["any", "none", "auth", "rate_limit", "timeout", "schema", "other"]] = None,
    since: Optional[str] = Query(None, description="ISO date or time, UTC, inclusive"),
    until: Optional[str] = Query(None, description="ISO date or time, UTC, exclusive"),
    limit: int = Query(500, ge=1, le=5000), offset: int = Query(0, ge=0),
):
    """Calls in time order, with a summary over every call that matches (not only this page)."""
    db = _db()
    try:
        page = jev_calls.list_calls(db.conn, _call_filters(run_id, ref_id, base_url, kind, decision, tier, error,
                                                           since, until), limit, offset)
        _attach_flags(db.conn, page["rows"])
        return page
    finally:
        db.close()


def _attach_flags(conn: sqlite3.Connection, rows: list[dict]) -> None:
    """Add each row's Check scoring flag names (job_flags) for its run and job."""
    runs = sorted({r["run_id"] for r in rows if r["run_id"]})
    if not runs:
        return
    try:
        found = conn.execute(
            f"SELECT run_id, ref_id, flag FROM job_flags WHERE run_id IN ({','.join('?' * len(runs))}) ORDER BY flag",
            runs).fetchall()
    except sqlite3.OperationalError:
        return
    by: dict[tuple[str, str], list[str]] = {}
    for run_id, ref_id, flag in found:
        by.setdefault((run_id, str(ref_id)), []).append(flag)
    for r in rows:
        r["flags"] = by.get((r["run_id"], r["ref_id"]), [])


@app.get("/api/jev/runs", response_model=list[JevRunCalls])
def jev_call_runs():
    """Runs that have JEV calls, newest first. "" is a scorer run outside the orchestrator."""
    db = _db()
    try:
        return jev_calls.run_ids(db.conn)
    finally:
        db.close()


@app.get("/api/jev/calls/{call_id}", response_model=JevCallDetail)
def jev_call_detail(call_id: int):
    js = _jev()
    threshold = js.NOUL_YES if js else NOUL_YES_DEFAULT
    allowed = js.ALLOWED_FAMILIES if js else ALLOWED_FAMILIES_DEFAULT
    db = _db()
    try:
        call = jev_calls.get_call(db.conn, call_id)
        if not call:
            raise HTTPException(404, f"No JEV call {call_id}.")
        pair = jev_calls.pair_of(db.conn, call) if not call["error_category"] else None
        ad = call if call["question_set"] == "ad" else pair
        try:
            flags = [dict(r) for r in db.conn.execute(
                "SELECT flag, run_id, detail FROM job_flags WHERE run_id = ? AND ref_id = ? ORDER BY flag",
                (call["run_id"], call["ref_id"]))]
        except sqlite3.OperationalError:
            flags = []
        lengths = [r[0] for r in db.conn.execute(
            "SELECT desc_chars FROM jev_calls WHERE run_id = ? AND question_set = 'ad' AND desc_chars >= 1000",
            (call["run_id"],))]
        cap = Counter(lengths).most_common(1)
        may_be_cut = bool(cap and cap[0][1] >= 3 and call["desc_chars"] == cap[0][0])
    finally:
        db.close()
    return JevCallDetail(call=call, pair=pair, questions=jev_calls.questions(ad or {}, threshold, allowed),
                         threshold=threshold, flags=flags, may_be_cut=may_be_cut)


@app.get("/api/jev/job-calls", response_model=list[JevCall])
def jev_job_calls(ref_id: str, base_url: Optional[str] = None):
    """Every call for one job across runs, oldest first. Calls without a stored base_url match too."""
    db = _db()
    try:
        rows = jev_calls.calls_for_job(db.conn, ref_id, base_url)
        _attach_flags(db.conn, rows)
        return rows
    finally:
        db.close()
