"""Impact metrics for Analytics (finding 8): is the search working, and does JEV agree with you?

Pure functions over register rows (dicts with "status", "metadata", "first_seen_at", "jev_decision").
No database writes here; api.py reads the rows and calls these.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Iterable, Optional

from job_db import (
    BY_USER,
    STATUS_APPLIED,
    STATUS_APPLY,
    STATUS_AUTO_FILTERED,
    STATUS_INTERVIEW,
    STATUS_NEW,
    STATUS_NO_REPLY,
    STATUS_PASSED,
    STATUS_REJECTED,
    STATUS_REVIEWED,
    STATUS_WATCH,
    _parse_utc,
    applied_at_of,
    pending_since,
)
from jev_rules import level_from_title

APPLIED_STAGES = (STATUS_APPLIED, STATUS_INTERVIEW, STATUS_REJECTED, STATUS_NO_REPLY, STATUS_AUTO_FILTERED)
USER_YES = (STATUS_APPLY, STATUS_WATCH, *APPLIED_STAGES)
USER_NO = (STATUS_PASSED,)
TRIAGE_FROM = (STATUS_NEW, STATUS_REVIEWED)
TARGET_PER_WEEK = 20
LOW_N = 5
STALE_PENDING_DAYS = 7


def _meta(r: dict) -> dict:
    return r.get("metadata") or {}


def applied(r: dict) -> bool:
    return r.get("status") in APPLIED_STAGES


def reached_interview(r: dict) -> bool:
    """Interview now, or an interview_at stamp: a job rejected after the interview still counts."""
    return r.get("status") == STATUS_INTERVIEW or bool(_meta(r).get("interview_at"))


def replied(r: dict) -> bool:
    """The employer answered: an interview or a rejection. No Reply after applied is no answer."""
    m = _meta(r)
    return r.get("status") in (STATUS_INTERVIEW, STATUS_REJECTED) or bool(m.get("interview_at") or m.get("rejected_at"))


def week_start(dt: datetime) -> str:
    d = dt.astimezone(timezone.utc).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def applications_per_week(rows: Iterable[dict], now: datetime, weeks: int = 12) -> list[dict]:
    """Applications by the Monday of their week (UTC), the last `weeks` weeks, oldest first. Empty weeks show 0."""
    this = datetime.fromisoformat(week_start(now))
    keys = [(this - timedelta(weeks=i)).date().isoformat() for i in range(weeks - 1, -1, -1)]
    counts = dict.fromkeys(keys, 0)
    for r in rows:
        if not applied(r):
            continue
        at, _ = applied_at_of(r)
        if at and (k := week_start(at)) in counts:
            counts[k] += 1
    return [{"week": k, "count": v} for k, v in counts.items()]


def _first_user_decision(r: dict) -> Optional[dict]:
    for h in _meta(r).get("status_history") or []:
        if h.get("by") == BY_USER and h.get("from") in TRIAGE_FROM and h.get("to") not in TRIAGE_FROM:
            return h
    return None


def days_to_decision(rows: Iterable[dict]) -> tuple[Optional[float], int]:
    """Median days from first seen to your first triage move (by=user, out of New or Pending Review), and n.
    Moves logged before the "by" field have no writer, so they do not count."""
    days = []
    for r in rows:
        h = _first_user_decision(r)
        seen, at = _parse_utc(r.get("first_seen_at")), _parse_utc(h.get("at") if h else None)
        if seen and at and at >= seen:
            days.append((at - seen).total_seconds() / 86400)
    return (round(median(days), 1) if days else None), len(days)


def _jev(r: dict) -> str:
    return str(r.get("jev_decision") or _meta(r).get("jev_decision") or "").strip().lower()


def _user_verdict(r: dict) -> Optional[str]:
    """Your decision on the row: "yes", "no", or None while you have not decided."""
    status = r.get("status")
    if status in USER_YES:
        return "yes"
    if status in USER_NO:
        return None if _meta(r).get("auto_passed_at") else "no"
    return None


def jev_agreement(rows: Iterable[dict]) -> dict:
    """How often your decision matches JEV's: accept vs a yes, reject vs Passed. Only jobs JEV scored and you decided."""
    agree = n = accept_but_passed = reject_but_kept = 0
    for r in rows:
        jev, you = _jev(r), _user_verdict(r)
        if jev not in ("accept", "reject") or you is None:
            continue
        n += 1
        if (jev == "accept") == (you == "yes"):
            agree += 1
        elif jev == "accept":
            accept_but_passed += 1
        else:
            reject_but_kept += 1
    return {"n": n, "agree": agree, "rate": (agree / n) if n else None,
            "accept_but_passed": accept_but_passed, "reject_but_kept": reject_but_kept}


def _fit_band(r: dict) -> str:
    try:
        fit = float(_meta(r).get("FIT_SCORE"))
    except (TypeError, ValueError):
        return "(none)"
    return "80+" if fit >= 80 else "60-79" if fit >= 60 else "40-59" if fit >= 40 else "<40"


def _group(rows: list[dict], key) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for r in rows:
        if applied(r):
            groups.setdefault(key(r) or "(none)", []).append(r)
    out = []
    for k, rs in groups.items():
        n, rep, itv = len(rs), sum(1 for r in rs if replied(r)), sum(1 for r in rs if reached_interview(r))
        out.append({"key": k, "applied": n, "replied": rep, "interviews": itv, "reply_rate": rep / n,
                    "interview_rate": itv / n, "low_n": n < LOW_N})
    return sorted(out, key=lambda g: -g["applied"])


def conversion(rows: list[dict]) -> dict:
    """Reply and interview rates per board, lane, title level and fit band. Applications only."""
    return {
        "by_board": _group(rows, lambda r: r.get("cluster")),
        "by_lane": _group(rows, lambda r: _meta(r).get("lane")),
        "by_level": _group(rows, lambda r: level_from_title(r.get("title") or "")),
        "by_fit_band": _group(rows, _fit_band),
    }


def attention(rows: list[dict], now: datetime) -> dict:
    """Things that need you: Pending Review about to be auto-passed, applications with no logged date."""
    stale = 0
    for r in rows:
        if r.get("status") == STATUS_REVIEWED and (since := pending_since(r)) and (now - since).days > STALE_PENDING_DAYS:
            stale += 1
    missing = sum(1 for r in rows if applied(r) and applied_at_of(r)[1] != "logged")
    return {"stale_pending": stale, "missing_applied_at": missing}


def impact(rows: list[dict], now: datetime) -> dict:
    n_applied = sum(1 for r in rows if applied(r))
    n_replied = sum(1 for r in rows if applied(r) and replied(r))
    n_interview = sum(1 for r in rows if applied(r) and reached_interview(r))
    med, n_dec = days_to_decision(rows)
    weeks = applications_per_week(rows, now)
    return {
        "applications_per_week": weeks,
        "target_per_week": TARGET_PER_WEEK,
        "applied_this_week": weeks[-1]["count"],
        "applied": n_applied,
        "replied": n_replied,
        "reply_rate": (n_replied / n_applied) if n_applied else None,
        "interviews": n_interview,
        "interview_rate": (n_interview / n_applied) if n_applied else None,
        "days_to_decision_median": med,
        "days_to_decision_n": n_dec,
        "jev_agreement": jev_agreement(rows),
    }
