#!/usr/bin/env python3
"""
Standalone job registry.

Primary key is (base_url, ref_id):
  base_url  = canonical job URL with tracking query stripped
  ref_id    = site-specific listing id parsed from the link

Typical scrape loop for one cluster (e.g. "linkedin"):

    db = JobDB("database/jobs.sqlite")
    seen = db.load_ref_ids(cluster="linkedin")          # verification list
    for job in scraped_jobs:
        ref_id, base_url = parse_job_identity(job["link"], job["source"])
        if ref_id in seen:                              # already registered
            db.touch(base_url, ref_id)                  # optional last_seen bump
            continue
        db.register(job, status="New")                  # insert + mark New
        seen.add(ref_id)
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.parse import parse_qs, urlparse, urlunparse


DEFAULT_DB_PATH = "database/jobs.sqlite"
DATA_DB_PATH = "data/jobs.sqlite"
DB_PATH_ENV = "JOB_DB_PATH"
REPO_ROOT = Path(__file__).resolve().parent
LOCAL_ENV_FILES = (".env.local", ".env")


def load_local_env() -> None:
    """Read .env.local, then .env, from this folder. A variable that is already set wins."""
    from dotenv import load_dotenv

    for name in LOCAL_ENV_FILES:
        load_dotenv(REPO_ROOT / name, override=False)


def repo_path(raw: str | Path) -> Path:
    """A path from an env file or variable. A relative path is relative to this folder, not to the cwd."""
    path = Path(raw).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


def sqlite_uri(path: str | Path, *, read_only: bool = False) -> str:
    """A SQLite file: URI for path, for sqlite3.connect(..., uri=True) and for ATTACH on such a connection.

    Relative paths resolve from the current directory. A Windows path becomes file:///E:/dir/jobs.sqlite on any
    OS (so it can be tested off Windows). Spaces, #, ? and % are percent-encoded; a raw # or ? would end the path.
    Windows CPython builds SQLite without SQLITE_USE_URI, so a file: string only means a URI on a uri=True connection.
    """
    from urllib.parse import quote

    text = str(path)
    if _WINDOWS_DRIVE.match(text):
        from pathlib import PureWindowsPath
        posix = "/" + PureWindowsPath(text).as_posix()
    else:
        posix = Path(text).expanduser().resolve().as_posix()
        if not posix.startswith("/"):
            posix = "/" + posix
    uri = "file://" + quote(posix, safe="/:")
    return uri + ("?mode=ro" if read_only else "")


def connect_uri(path: str | Path, *, read_only: bool = False, timeout: float = 30) -> sqlite3.Connection:
    """Open path through a file: URI so ATTACH on this connection takes URIs too (read-only sources)."""
    return sqlite3.connect(sqlite_uri(path, read_only=read_only), uri=True, timeout=timeout)


def resolve_db_path(explicit: str | Path | None = None) -> Path:
    """
    Prefer an explicit --db, then JOB_DB_PATH (relative to this folder). Otherwise use
    database/jobs.sqlite if it exists, else data/jobs.sqlite. Never open two files silently.
    """
    if explicit:
        return Path(explicit)
    if os.environ.get(DB_PATH_ENV):
        return repo_path(os.environ[DB_PATH_ENV])
    root = Path(DEFAULT_DB_PATH)
    nested = Path(DATA_DB_PATH)
    if root.exists():
        return root
    if nested.exists():
        return nested
    return root

CLUSTER_LINKEDIN = "linkedin"
CLUSTER_SEEK = "seek"
CLUSTER_EFC = "efinancialcareers"
CLUSTER_INDEED = "indeed"
CLUSTER_GLASSDOOR = "glassdoor"

SOURCE_ALIASES = {
    "linkedin": CLUSTER_LINKEDIN,
    "seek": CLUSTER_SEEK,
    "efinancialcareers": CLUSTER_EFC,
    "efc": CLUSTER_EFC,
    "e-financial-careers": CLUSTER_EFC,
    "indeed": CLUSTER_INDEED,
    "au.indeed": CLUSTER_INDEED,
    "glassdoor": CLUSTER_GLASSDOOR,
    "gd": CLUSTER_GLASSDOOR,
    "glassdoor.com.au": CLUSTER_GLASSDOOR,
}

STATUS_NEW = "New"
STATUS_WATCH = "Watch"
STATUS_APPLY = "Apply"
STATUS_IN_QUEUE = "In queue"
STATUS_SKIP = "Skip"
STATUS_REVIEWED = "Pending Review"
STATUS_NO_REPLY = "No Reply after applied"
STATUS_AUTO_FILTERED = "Likely Auto-Filtered"
STATUS_PASSED = "Passed"
STATUS_APPLIED = "Applied"
STATUS_INTERVIEW = "Interview"
STATUS_REJECTED = "Rejected"

CANONICAL_STATUSES = (
    STATUS_NEW,
    STATUS_WATCH,
    STATUS_APPLY,
    STATUS_IN_QUEUE,
    STATUS_SKIP,
    STATUS_REVIEWED,
    STATUS_PASSED,
    STATUS_APPLIED,
    STATUS_INTERVIEW,
    STATUS_REJECTED,
    STATUS_NO_REPLY,
    STATUS_AUTO_FILTERED,
)

SCORER_REJECT_STATUS = STATUS_SKIP

BY_USER, BY_JEV, BY_IMPORT, BY_SYSTEM = "user", "jev", "import", "system"
STATUS_WRITERS = (BY_USER, BY_JEV, BY_IMPORT, BY_SYSTEM)

PROTECTED_STATUSES = {STATUS_PASSED, STATUS_APPLIED, STATUS_INTERVIEW, STATUS_REJECTED}
ALLOWED_FORWARD = {
    STATUS_PASSED: {STATUS_APPLIED},
    STATUS_APPLIED: {STATUS_INTERVIEW, STATUS_REJECTED},
    STATUS_INTERVIEW: {STATUS_REJECTED, STATUS_APPLIED},
}
SEMI_PROTECTED_STATUSES = {STATUS_REVIEWED, STATUS_IN_QUEUE}
USER_FORWARD = {
    STATUS_REVIEWED: {STATUS_APPLY, STATUS_WATCH, STATUS_PASSED, STATUS_SKIP, STATUS_APPLIED, STATUS_IN_QUEUE},
    STATUS_IN_QUEUE: {STATUS_APPLY, STATUS_WATCH, STATUS_PASSED, STATUS_SKIP, STATUS_APPLIED, STATUS_REVIEWED},
}

_STATUS_ALIASES = {
    "new": STATUS_NEW,
    "watch": STATUS_WATCH,
    "apply": STATUS_APPLY,
    "in queue": STATUS_IN_QUEUE,
    "queue": STATUS_IN_QUEUE,
    "queued": STATUS_IN_QUEUE,
    "skip": STATUS_SKIP,
    "reviewed": STATUS_REVIEWED,
    "review": STATUS_REVIEWED,
    "reviwed": STATUS_REVIEWED,
    "pending": STATUS_REVIEWED,
    "pending review": STATUS_REVIEWED,
    "passed": STATUS_PASSED,
    "pass": STATUS_PASSED,
    "applied": STATUS_APPLIED,
    "interview": STATUS_INTERVIEW,
    "interviews": STATUS_INTERVIEW,
    "rejected": STATUS_REJECTED,
    "reject": STATUS_REJECTED,
    "failed": STATUS_REJECTED,
    "no reply": STATUS_NO_REPLY,
    "no reply after applied": STATUS_NO_REPLY,
    "noreply": STATUS_NO_REPLY,
    "likely auto-filtered": STATUS_AUTO_FILTERED,
    "auto filtered": STATUS_AUTO_FILTERED,
    "auto-filtered": STATUS_AUTO_FILTERED,
}


class ProtectedStatusError(ValueError):
    """Raised when a write would clobber a human-locked status."""


class StatusConflictError(ValueError):
    """Raised when a compare-and-set write finds the row in another status than the caller expected."""

    def __init__(self, current: str | None, expected: str):
        self.current, self.expected = current, expected
        super().__init__(f"status is {current}, expected {expected}; the row changed since")


class SoftDuplicateError(ValueError):
    """Raised when title+company+JD prefix already exist on another row."""

    def __init__(self, existing: dict):
        self.existing = existing
        rid = existing.get("ref_id")
        st = existing.get("status")
        src = existing.get("cluster") or existing.get("source")
        super().__init__(
            f"soft-duplicate of {src} ref_id={rid} status={st}"
        )


def normalize_status(raw: str | None) -> str:
    key = " ".join(str(raw or "").strip().lower().split())
    if key in _STATUS_ALIASES:
        return _STATUS_ALIASES[key]
    for item in CANONICAL_STATUSES:
        if item.lower() == key:
            return item
    raise ValueError(f"Unknown status {raw!r}. Use one of: {', '.join(CANONICAL_STATUSES)}")


def is_protected(status: str | None) -> bool:
    try:
        return normalize_status(status) in PROTECTED_STATUSES
    except ValueError:
        return False


def is_semi_protected(status: str | None) -> bool:
    try:
        return normalize_status(status) in SEMI_PROTECTED_STATUSES
    except ValueError:
        return False


def status_blocks_status_write(status: str | None) -> bool:
    try:
        n = normalize_status(status)
    except ValueError:
        return False
    return n in PROTECTED_STATUSES or n in SEMI_PROTECTED_STATUSES


def status_write_allowed(current: str | None, new: str | None, force: bool = False,
                         by: Optional[str] = None) -> bool:
    """by: the writer (STATUS_WRITERS). Only BY_USER gets the USER_FORWARD moves."""
    if force:
        return True
    try:
        cur = normalize_status(current)
        nxt = normalize_status(new)
    except ValueError:
        return False
    if cur == nxt:
        return True
    if nxt in ALLOWED_FORWARD.get(cur, set()):
        return True
    if by == BY_USER and nxt in USER_FORWARD.get(cur, set()):
        return True
    return not status_blocks_status_write(cur)


SCORE_MOVABLE = frozenset({STATUS_NEW, STATUS_APPLY, STATUS_WATCH})


def score_may_move(status: str | None) -> bool:
    try:
        return normalize_status(status) in SCORE_MOVABLE
    except ValueError:
        return not str(status or "").strip()


def status_blocks_score_write(status: str | None) -> bool:
    return is_protected(status)


def lock_kind(status: str | None) -> Optional[str]:
    """"protected", "reviewed", or None. The UI shows the lock and the rule from this."""
    if is_protected(status):
        return "protected"
    if is_semi_protected(status):
        return "reviewed"
    return None


UNLOCK_NONE, UNLOCK_ALL = "none", "all"
UNLOCK_SCOPES = (UNLOCK_NONE, UNLOCK_ALL)
STATUS_HISTORY_KEEP = 50
NO_REPLY_AFTER_DAYS = 14
AUTO_FILTERED_AFTER_DAYS = 30
AUTO_PASS_AFTER_DAYS = 14
LIVE_APPLIED_STATUSES = {STATUS_APPLIED, STATUS_INTERVIEW, STATUS_REJECTED}


_STAGE_STAMPS = ((STATUS_APPLIED, "applied_at"), (STATUS_INTERVIEW, "interview_at"), (STATUS_REJECTED, "rejected_at"))


def _stamps_after(status: str) -> tuple[str, ...]:
    """The stamps of the stages a row in this status has not reached (all of them before Applied).
    No Reply after applied is still an application, so it keeps every stamp."""
    if status in (STATUS_NO_REPLY, STATUS_AUTO_FILTERED):
        return ()
    stages = [st for st, _ in _STAGE_STAMPS]
    reached = stages.index(status) + 1 if status in stages else 0
    return tuple(k for _, k in _STAGE_STAMPS[reached:])


def _parse_utc(raw: Any) -> Optional[datetime]:
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def pending_since(row: dict) -> Optional[datetime]:
    """When the row last entered Pending Review: the history entry, else status_changed_at, else first seen."""
    meta = row.get("metadata") or {}
    into = [h for h in (meta.get("status_history") or []) if h.get("to") == STATUS_REVIEWED]
    return _parse_utc(into[-1]["at"] if into else meta.get("status_changed_at")) or _parse_utc(row.get("first_seen_at"))


def applied_at_of(row: dict) -> tuple[Optional[datetime], str]:
    """The one applied_at rule for every UI: the logged stamp, else last/first seen for live rows ("estimated")."""
    dt = _parse_utc((row.get("metadata") or {}).get("applied_at"))
    if dt:
        return dt, "logged"
    if row.get("status") in LIVE_APPLIED_STATUSES:
        dt = _parse_utc(row.get("last_seen_at")) or _parse_utc(row.get("first_seen_at"))
        if dt:
            return dt, "estimated"
    return None, ""



_LINKEDIN_ID = re.compile(r"/jobs/view/(?:[^/?]*-)?(\d+)", re.I)
_SEEK_ID = re.compile(r"/job/(\d+)", re.I)
_EFC_ID = re.compile(r"\.id(\d+)\b", re.I)
_INDEED_JK = re.compile(r"(?:[?&]jk=|[?&]vjk=|/viewjob\?jk=)([a-f0-9]+)", re.I)
_GLASSDOOR_JL = re.compile(r"(?:[?&]jl=|[?&]jobListingId=)(\d+)", re.I)
_GENERIC_ID = re.compile(r"(?:job|jobs|view|id)[/_\-.](\d{5,})", re.I)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_cluster(source: str) -> str:
    key = (source or "").strip().lower().replace(" ", "")
    return SOURCE_ALIASES.get(key, key or "unknown")


def strip_query(url: str) -> str:
    """Drop tracking params (?position, refId, trackingId, utm_*, etc.)."""
    parsed = urlparse(url or "")
    return urlunparse(parsed._replace(query="", fragment=""))


def extract_ref_id(url: str, source: str = "") -> Optional[str]:
    """Pull the stable listing id from a job URL."""
    cluster = normalize_cluster(source)
    raw = url or ""

    if cluster == CLUSTER_LINKEDIN:
        m = _LINKEDIN_ID.search(raw)
        if m:
            return m.group(1)
    elif cluster == CLUSTER_SEEK:
        m = _SEEK_ID.search(raw)
        if m:
            return m.group(1)
    elif cluster == CLUSTER_EFC:
        m = _EFC_ID.search(raw)
        if m:
            return m.group(1)
    elif cluster == CLUSTER_INDEED:
        m = _INDEED_JK.search(raw)
        if m:
            return m.group(1)
        q = parse_qs(urlparse(raw).query)
        if q.get("jk"):
            return q["jk"][0]
    elif cluster == CLUSTER_GLASSDOOR:
        m = _GLASSDOOR_JL.search(raw)
        if m:
            return m.group(1)
        q = parse_qs(urlparse(raw).query)
        if q.get("jl"):
            return q["jl"][0]

    for pat in (_LINKEDIN_ID, _SEEK_ID, _EFC_ID, _INDEED_JK, _GLASSDOOR_JL, _GENERIC_ID):
        m = pat.search(raw)
        if m:
            return m.group(1)

    q = parse_qs(urlparse(raw).query)
    for key in ("currentJobId", "jobId", "jobid", "jk"):
        if q.get(key):
            return q[key][0]
    return None


def extract_base_url(url: str, source: str = "") -> str:
    """
    Canonical identity URL (no tracking query).

    LinkedIn:  https://au.linkedin.com/jobs/view/head-of-...-4466799770
    Seek:      https://www.seek.com.au/job/94599919
    eFC:       https://www.efinancialcareers.com.au/jobs-Australia-Sydney-....id24790724
    Indeed:    https://au.indeed.com/viewjob?jk={jk}   (jk must stay — it is the id)
    Glassdoor: https://www.glassdoor.com.au/job-listing/j?jl={jl}  (jl must stay)
    """
    cluster = normalize_cluster(source)
    if cluster == CLUSTER_INDEED:
        jk = extract_ref_id(url or "", source)
        if jk:
            return f"https://au.indeed.com/viewjob?jk={jk}"
    if cluster == CLUSTER_GLASSDOOR:
        jl = extract_ref_id(url or "", source)
        if jl:
            return f"https://www.glassdoor.com.au/job-listing/j?jl={jl}"
    return strip_query(url or "")


def parse_job_identity(url: str, source: str = "") -> tuple[Optional[str], str]:
    """Return (ref_id, base_url)."""
    return extract_ref_id(url, source), extract_base_url(url, source)


def primary_key(base_url: str, ref_id: str) -> str:
    return f"{base_url}::{ref_id}"


SOFT_DESC_CHARS = 200

LEGACY_PACK_CUT = 1800
CUT_KEY = "description_cut"
CONFIRMED_KEY = "description_confirmed"
_NOT_CONFIRMED = (f"NOT (json_valid(metadata_json) AND json_extract(metadata_json, '$.{CONFIRMED_KEY}') IS NOT NULL)")
_NOT_FLAGGED = (f"NOT (json_valid(metadata_json) AND json_extract(metadata_json, '$.{CUT_KEY}') IS NOT NULL)")

MIN_JD_CHARS = 200
MAX_JD_ATTEMPTS = 5
JD_STATES = ("pending", "gave_up", "ok")
JD_BACKOFF_MINUTES = 30
_JD_MISSING = "length(trim(COALESCE(j.description, ''))) < ?"
SOFT_REPOST_DAYS = 14
_PUNCT = re.compile(r"[^\w\s&]+", re.UNICODE)
_SPACE = re.compile(r"\s+")
_BOARD_HEADING = re.compile(r"^(job description|ai job summary)\s+")
_COMPANY_NOISE = re.compile(
    r"\b("
    r"pty\.?\s*ltd\.?|proprietary\s+limited|limited|ltd\.?|"
    r"incorporated|inc\.?|llc|plc|co\.?|"
    r"holdings?|group|in australia|australia|australasia|the"
    r")\b",
    re.I,
)


def _norm_text(raw: str | None) -> str:
    text = (raw or "").replace("\u00a0", " ")
    text = _PUNCT.sub(" ", text.lower())
    return _SPACE.sub(" ", text).strip()


def normalize_company_name(raw: str | None) -> str:
    text = _norm_text(raw)
    text = _COMPANY_NOISE.sub(" ", text)
    return _SPACE.sub(" ", text).strip()


def parse_listing_date(*candidates: Any) -> Optional[datetime]:
    """Best posted/first-seen timestamp from job dict, row, or raw strings."""
    for raw in candidates:
        if raw is None:
            continue
        if isinstance(raw, datetime):
            dt = raw
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        text = str(raw).strip()
        if not text:
            continue
        text = text.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(text)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def listing_posted_at(job: dict | None) -> Optional[datetime]:
    """Prefer board posted_at; fall back to first_seen_at."""
    job = job or {}
    meta = job.get("metadata") or {}
    return parse_listing_date(
        job.get("posted_at"),
        job.get("postedDate"),
        job.get("posted_date"),
        meta.get("posted_at"),
        meta.get("postedDate"),
        meta.get("posted_date"),
        job.get("first_seen_at"),
    )


def is_repost_window(a: Optional[datetime], b: Optional[datetime], days: int = SOFT_REPOST_DAYS) -> bool:
    """True when the two dates are 14+ days apart (treat as a new posting)."""
    if not a or not b:
        return False
    return abs((a - b).total_seconds()) >= days * 86400


def soft_fingerprint(title: str | None, company: str | None, description: str | None) -> str:
    """title + employer + first 200 chars of JD, normalised."""
    title_n = _norm_text(title)
    company_n = normalize_company_name(company)
    desc_n = _BOARD_HEADING.sub("", _norm_text(description)).strip()[:SOFT_DESC_CHARS]
    return f"{title_n}\n{company_n}\n{desc_n}"



SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    base_url        TEXT NOT NULL,
    ref_id          TEXT NOT NULL,
    cluster         TEXT NOT NULL,
    source          TEXT,
    title           TEXT,
    company         TEXT,
    location        TEXT,
    link            TEXT,
    description     TEXT,
    status          TEXT NOT NULL DEFAULT 'New',
    first_seen_at   TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    metadata_json   TEXT NOT NULL DEFAULT '{}',
    is_financial_services INTEGER CHECK (is_financial_services IN (0, 1)),
    PRIMARY KEY (base_url, ref_id)
);

CREATE INDEX IF NOT EXISTS idx_jobs_cluster_status
    ON jobs (cluster, status);

CREATE INDEX IF NOT EXISTS idx_jobs_cluster_ref
    ON jobs (cluster, ref_id);

CREATE TABLE IF NOT EXISTS jd_fetch (
    base_url        TEXT NOT NULL,
    ref_id          TEXT NOT NULL,
    attempts        INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TEXT,
    last_error      TEXT,
    state           TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'gave_up', 'ok')),
    PRIMARY KEY (base_url, ref_id)
);
"""


class JobDB:
    def __init__(self, path: str | Path = DEFAULT_DB_PATH):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "JobDB":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


    def load_ref_ids(self, cluster: str) -> set[str]:
        """Verification list: every ref_id already stored for this cluster."""
        cluster = normalize_cluster(cluster)
        rows = self.conn.execute(
            f"SELECT ref_id FROM jobs WHERE cluster = ? AND {_NOT_FLAGGED}",
            (cluster,),
        ).fetchall()
        return {r["ref_id"] for r in rows}

    def load_keys(self, cluster: Optional[str] = None) -> set[tuple[str, str]]:
        """Verification list as (base_url, ref_id) pairs."""
        if cluster:
            rows = self.conn.execute(
                "SELECT base_url, ref_id FROM jobs WHERE cluster = ?",
                (normalize_cluster(cluster),),
            ).fetchall()
        else:
            rows = self.conn.execute("SELECT base_url, ref_id FROM jobs").fetchall()
        return {(r["base_url"], r["ref_id"]) for r in rows}

    def exists(self, base_url: str, ref_id: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM jobs WHERE base_url = ? AND ref_id = ? LIMIT 1",
            (base_url, ref_id),
        ).fetchone()
        return row is not None

    def get(self, base_url: str, ref_id: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM jobs WHERE base_url = ? AND ref_id = ?",
            (base_url, ref_id),
        ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_jobs(
        self,
        cluster: Optional[str] = None,
        status: Optional[str] = None,
    ) -> list[dict]:
        sql = "SELECT * FROM jobs WHERE 1=1"
        args: list[Any] = []
        if cluster:
            sql += " AND cluster = ?"
            args.append(normalize_cluster(cluster))
        if status:
            sql += " AND status = ?"
            args.append(status)
        sql += " ORDER BY first_seen_at DESC"
        return [self._row_to_dict(r) for r in self.conn.execute(sql, args)]

    def query_jobs(
        self,
        status: Optional[str] = None,
        cluster: Optional[str] = None,
        lane: Optional[str] = None,
        text: Optional[str] = None,
        days: Optional[int] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[dict]:
        """Inbox / pack query. status is case-insensitive and may be a list."""
        sql = "SELECT * FROM jobs WHERE 1=1"
        args: list[Any] = []
        if status:
            wanted = [normalize_status(s) for s in (status if isinstance(status, (list, tuple)) else [status])]
            sql += " AND status IN (%s)" % ",".join("?" * len(wanted))
            args.extend(wanted)
        if cluster:
            sql += " AND cluster = ?"
            args.append(normalize_cluster(cluster))
        if lane:
            sql += " AND instr(lower(ifnull(metadata_json,'')), ?) > 0"
            args.append(f'"lane": "{lane.lower()}"')
        if text:
            needle = f"%{text.strip().lower()}%"
            sql += (
                " AND (lower(ifnull(title,'')) LIKE ?"
                " OR lower(ifnull(company,'')) LIKE ?"
                " OR lower(ifnull(description,'')) LIKE ?"
                " OR lower(ifnull(ref_id,'')) LIKE ?)"
            )
            args.extend([needle, needle, needle, needle])
        if days and days > 0:
            sql += " AND first_seen_at >= datetime('now', ?)"
            args.append(f"-{int(days)} days")
        sql += " ORDER BY first_seen_at DESC"
        if limit and limit > 0:
            sql += " LIMIT ?"
            args.append(int(limit))
            if offset:
                sql += " OFFSET ?"
                args.append(int(offset))
        return [self._row_to_dict(r) for r in self.conn.execute(sql, args)]

    def status_counts(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT status, COUNT(*) AS n FROM jobs GROUP BY status ORDER BY n DESC"
        ).fetchall()
        return {r["status"]: int(r["n"]) for r in rows}

    def cluster_counts(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT cluster, COUNT(*) AS n FROM jobs GROUP BY cluster ORDER BY n DESC"
        ).fetchall()
        return {r["cluster"]: int(r["n"]) for r in rows}

    def lane_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in self.list_jobs():
            lane = (row.get("metadata") or {}).get("lane") or "?"
            counts[lane] = counts.get(lane, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))

    def keyword_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in self.list_jobs():
            kw = (row.get("metadata") or {}).get("keyword") or "?"
            counts[kw] = counts.get(kw, 0) + 1
        return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


    def find_soft_duplicate(
        self,
        title: str | None,
        company: str | None,
        description: str | None,
        posted_at: Any = None,
        exclude_ref_id: str | None = None,
        exclude_base_url: str | None = None,
    ) -> Optional[dict]:
        """Match title + employer + JD[:200] unless posted dates are 14+ days apart.

        A Rejected match always blocks: the employer already said no to this role."""
        needle = soft_fingerprint(title, company, description)
        if needle == "\n\n":
            return None
        incoming_dt = parse_listing_date(posted_at)
        rows = self.conn.execute("SELECT * FROM jobs").fetchall()
        for raw in rows:
            row = self._row_to_dict(raw)
            if exclude_ref_id and row["ref_id"] == exclude_ref_id:
                if not exclude_base_url or row["base_url"] == exclude_base_url:
                    continue
            if soft_fingerprint(row.get("title"), row.get("company"), row.get("description")) != needle:
                continue
            existing_dt = listing_posted_at(row)
            if (incoming_dt and existing_dt and is_repost_window(incoming_dt, existing_dt)
                    and row.get("status") != STATUS_REJECTED):
                continue
            return row
        return None

    def register(
        self,
        job: dict,
        status: str = "New",
        extra_metadata: Optional[dict] = None,
    ) -> dict:
        """
        Insert a newly seen listing. Raises if (base_url, ref_id) already exists.
        Raises SoftDuplicateError if title+company+JD prefix already exist.
        Use ingest() if you want skip-or-insert in one call.
        """
        hit = self.find_soft_duplicate(
            job.get("title"),
            job.get("company"),
            job.get("description"),
            posted_at=listing_posted_at(job) or job.get("posted_at") or job.get("postedDate"),
        )
        if hit:
            raise SoftDuplicateError(hit)
        record = self._job_to_record(job, status=status, extra_metadata=extra_metadata)
        cols = ", ".join(record.keys())
        placeholders = ", ".join("?" for _ in record)
        self.conn.execute(
            f"INSERT INTO jobs ({cols}) VALUES ({placeholders})",
            list(record.values()),
        )
        self.conn.commit()
        return record

    def ingest(
        self,
        job: dict,
        seen: Optional[set[str]] = None,
        status_on_insert: str = "New",
        extra_metadata: Optional[dict] = None,
    ) -> str:
        """
        Cluster workflow helper.

        Returns:
            "skipped"       — ref_id already in verification list / DB
            "soft_skipped"  — title+company+JD prefix already in DB (other board)
            "inserted"      — registered with status_on_insert (default New)
        """
        source = job.get("source") or ""
        link = job.get("link") or ""
        ref_id, base_url = parse_job_identity(link, source)
        if not ref_id:
            raise ValueError(f"Cannot parse ref_id from link: {link!r}")

        if seen is not None and ref_id in seen:
            self.touch(base_url, ref_id)
            return "skipped"
        if self.exists(base_url, ref_id):
            self.touch(base_url, ref_id)
            self.refresh_description(base_url, ref_id, job.get("description"))
            if seen is not None:
                seen.add(ref_id)
            return "skipped"

        try:
            self.register(job, status=status_on_insert, extra_metadata=extra_metadata)
        except SoftDuplicateError as e:
            existing = e.existing
            self.touch(existing["base_url"], existing["ref_id"])
            if seen is not None:
                seen.add(ref_id)
            return "soft_skipped"
        if seen is not None:
            seen.add(ref_id)
        return "inserted"

    def ingest_many(
        self,
        jobs: Iterable[dict],
        cluster: Optional[str] = None,
        status_on_insert: str = "New",
    ) -> dict[str, int]:
        """
        Load verification list once, then skip-or-insert each job.
        If cluster is given, the verification list is scoped to that cluster.
        If omitted, cluster is taken from each job's source.
        """
        stats = {"inserted": 0, "skipped": 0, "soft_skipped": 0, "errors": 0}
        cache: dict[str, set[str]] = {}

        def seen_for(src: str) -> set[str]:
            c = normalize_cluster(cluster or src)
            if c not in cache:
                cache[c] = self.load_ref_ids(c)
            return cache[c]

        for job in jobs:
            try:
                action = self.ingest(
                    job,
                    seen=seen_for(job.get("source") or cluster or ""),
                    status_on_insert=status_on_insert,
                )
                stats[action] += 1
            except Exception as e:
                stats["errors"] += 1
                print(f"[job_db] ingest error: {e}")
        return stats

    def delete_job(self, base_url: str, ref_id: str, force: bool = False) -> None:
        """Delete one row. Protected statuses require force=True."""
        row = self.get(base_url, ref_id)
        if not row:
            raise KeyError(f"No row for {base_url!r} {ref_id!r}")
        if (not force) and is_protected(row.get("status")):
            raise ProtectedStatusError(
                f"status={row.get('status')} is locked; refused delete of {ref_id}."
            )
        self.conn.execute(
            "DELETE FROM jobs WHERE base_url = ? AND ref_id = ?",
            (base_url, ref_id),
        )
        self.conn.commit()

    def flag_cut_descriptions(self) -> int:
        """Mark rows whose description is exactly LEGACY_PACK_CUT characters as cut. Returns the rows marked now.

        Idempotent. A real ad of exactly that length is marked once; the next fetch confirms it
        (refresh_description) and it is not marked again. Text and status do not change.
        """
        rows = self.conn.execute(
            f"SELECT base_url, ref_id, metadata_json FROM jobs WHERE length(description) = ? AND {_NOT_FLAGGED} AND {_NOT_CONFIRMED}",
            (LEGACY_PACK_CUT,),
        ).fetchall()
        now = utc_now_iso()
        for r in rows:
            try:
                meta = json.loads(r["metadata_json"] or "{}")
            except json.JSONDecodeError:
                meta = {}
            meta[CUT_KEY] = {"chars": LEGACY_PACK_CUT, "cause": "legacy_pack_cut", "flagged_at": now}
            self.conn.execute(
                "UPDATE jobs SET metadata_json = ? WHERE base_url = ? AND ref_id = ?",
                (json.dumps(meta, ensure_ascii=False), r["base_url"], r["ref_id"]),
            )
        self.conn.commit()
        return len(rows)


    def jd_missing_rows(
        self,
        source: Optional[str] = None,
        now: Optional[str] = None,
        max_attempts: int = MAX_JD_ATTEMPTS,
        include_gave_up: bool = False,
        respect_backoff: bool = True,
        limit: int = 0,
    ) -> list[dict]:
        """Ads with no usable description that a re-fetch may try now, fewest attempts first, newest first.

        An ad is skipped when it is ok or gave up, has max_attempts attempts, or was tried less than
        JD_BACKOFF_MINUTES * 2**(attempts - 1) minutes ago. Each row carries jd_attempts, jd_last_error, jd_state.
        """
        sql = (
            "SELECT j.*, COALESCE(f.attempts, 0) AS jd_attempts, f.last_attempt_at AS jd_last_attempt_at, "
            "f.last_error AS jd_last_error, COALESCE(f.state, 'pending') AS jd_state "
            "FROM jobs j LEFT JOIN jd_fetch f ON f.base_url = j.base_url AND f.ref_id = j.ref_id "
            f"WHERE {_JD_MISSING} AND COALESCE(f.state, 'pending') != 'ok'"
        )
        args: list[Any] = [MIN_JD_CHARS]
        if not include_gave_up:
            sql += " AND COALESCE(f.state, 'pending') = 'pending' AND COALESCE(f.attempts, 0) < ?"
            args.append(max_attempts)
        if source:
            sql += " AND j.cluster = ?"
            args.append(normalize_cluster(source))
        sql += " ORDER BY COALESCE(f.attempts, 0), j.first_seen_at DESC"
        rows = [self._row_to_dict(r) for r in self.conn.execute(sql, args)]
        if respect_backoff:
            now_dt = datetime.fromisoformat(now or utc_now_iso())
            rows = [r for r in rows if not _jd_backing_off(r, now_dt)]
        return rows[:limit] if limit else rows

    def jd_record_success(self, base_url: str, ref_id: str, text: str) -> str:
        """Store the fetched ad. Returns "updated" (text stored) or "kept" (the stored text is as long or longer)."""
        text = (text or "").strip()
        row = self.get(base_url, ref_id)
        if not row or not text:
            return "kept"
        outcome = "kept"
        if len((row.get("description") or "").strip()) < len(text):
            self.conn.execute("UPDATE jobs SET description = ? WHERE base_url = ? AND ref_id = ?", (text, base_url, ref_id))
            outcome = "updated"
        self._jd_write(base_url, ref_id, state="ok", error=None, bump=True)
        return outcome

    def jd_record_failure(self, base_url: str, ref_id: str, error: str, give_up: bool = False,
                          max_attempts: int = MAX_JD_ATTEMPTS, count: bool = True) -> str:
        """Record a failed try. Returns the new state: "pending", or "gave_up" at max_attempts or when give_up is set."""
        current = self.conn.execute("SELECT attempts FROM jd_fetch WHERE base_url = ? AND ref_id = ?",
                                    (base_url, ref_id)).fetchone()
        attempts = (current["attempts"] if current else 0) + (1 if count else 0)
        state = "gave_up" if give_up or attempts >= max_attempts else "pending"
        self._jd_write(base_url, ref_id, state=state, error=error, bump=count)
        return state

    def _jd_write(self, base_url: str, ref_id: str, state: str, error: Optional[str], bump: bool) -> None:
        self.conn.execute(
            "INSERT INTO jd_fetch (base_url, ref_id, attempts, last_attempt_at, last_error, state) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (base_url, ref_id) DO UPDATE SET attempts = attempts + ?, last_attempt_at = excluded.last_attempt_at, "
            "last_error = excluded.last_error, state = excluded.state",
            (base_url, ref_id, 1 if bump else 0, utc_now_iso(), error, state, 1 if bump else 0),
        )
        self.conn.commit()

    def jd_reset_gave_up(self) -> int:
        """Put every gave_up ad back to pending with no attempts, so the next re-fetch tries it again."""
        cur = self.conn.execute("UPDATE jd_fetch SET state = 'pending', attempts = 0 WHERE state = 'gave_up'")
        self.conn.commit()
        return cur.rowcount

    def jd_summary(self) -> dict:
        return jd_summary(self.conn)

    def cut_rows(self, source: Optional[str] = None) -> list[dict]:
        """Rows flagged as cut, newest first."""
        sql = f"SELECT * FROM jobs WHERE NOT ({_NOT_FLAGGED})"
        args: list[Any] = []
        if source:
            sql += " AND source = ?"
            args.append(source)
        return [self._row_to_dict(r) for r in self.conn.execute(sql + " ORDER BY first_seen_at DESC", args)]

    def replace_description(self, base_url: str, ref_id: str, text: str) -> None:
        """Store a full ad text for a row that was registered with a short one (intake retry)."""
        with self.conn:
            self.conn.execute("UPDATE jobs SET description = ? WHERE base_url = ? AND ref_id = ?",
                              (text, base_url, ref_id))

    def refresh_description(self, base_url: str, ref_id: str, text: str | None) -> str:
        """Store a fresh ad for a row flagged as cut. Returns what happened:

        "refreshed"  the new text is longer and starts like the stored text; it replaces it.
        "confirmed"  the new text is the stored text; the ad is really that long. The flag goes.
        "kept"       no flag, an empty fetch, or text that does not match; nothing changes.
        """
        row = self.get(base_url, ref_id)
        if not row or CUT_KEY not in (row.get("metadata") or {}):
            return "kept"
        old, new = row.get("description") or "", (text or "").strip()
        old_n, new_n = _norm_text(old), _norm_text(new)
        if not new_n or not new_n.startswith(old_n[:SOFT_DESC_CHARS]):
            return "kept"
        meta = dict(row["metadata"])
        cut = meta.pop(CUT_KEY)
        if len(new) > len(old):
            meta["description_refreshed"] = {"from_chars": len(old), "to_chars": len(new), "at": utc_now_iso(),
                                             "cause": cut.get("cause")}
            self.conn.execute(
                "UPDATE jobs SET description = ?, metadata_json = ? WHERE base_url = ? AND ref_id = ?",
                (new, json.dumps(meta, ensure_ascii=False), base_url, ref_id),
            )
            self.conn.commit()
            return "refreshed"
        if new_n == old_n:
            meta[CONFIRMED_KEY] = {"chars": len(old), "at": utc_now_iso()}
            self.conn.execute("UPDATE jobs SET metadata_json = ? WHERE base_url = ? AND ref_id = ?",
                              (json.dumps(meta, ensure_ascii=False), base_url, ref_id))
            self.conn.commit()
            return "confirmed"
        return "kept"

    def touch(self, base_url: str, ref_id: str) -> None:
        """Bump last_seen_at when a known listing appears again."""
        self.conn.execute(
            "UPDATE jobs SET last_seen_at = ? WHERE base_url = ? AND ref_id = ?",
            (utc_now_iso(), base_url, ref_id),
        )
        self.conn.commit()

    def set_status(self, base_url: str, ref_id: str, status: str, force: bool = False,
                   expected: Optional[str] = None, by: Optional[str] = None, note: Optional[str] = None) -> None:
        """Set workflow status. Protected / Reviewed rows require force=True except ALLOWED_FORWARD moves
        and, for by=BY_USER, USER_FORWARD moves (your triage of Pending Review).

        by: who asks for the write (STATUS_WRITERS). It goes into the status_history entry as "by".

        expected: compare-and-set. The write happens only while the row still holds this status, and
        then it may pass the lock: the caller is undoing its own move. Otherwise StatusConflictError.
        """
        if by is not None and by not in STATUS_WRITERS:
            raise ValueError(f"by must be one of {STATUS_WRITERS}")
        new_status = normalize_status(status)
        want = normalize_status(expected) if expected is not None else None
        row = self.get(base_url, ref_id)
        if not row:
            raise KeyError(f"No row for {base_url!r} {ref_id!r}")
        current = row.get("status")
        if want is not None:
            if current != want:
                raise StatusConflictError(current, want)
            force = True
        if not status_write_allowed(current, new_status, force=force, by=by):
            raise ProtectedStatusError(
                f"status={current} is locked; refused write to {new_status}. Pass force=True to override."
            )
        now = utc_now_iso()
        meta = dict(row.get("metadata") or {})
        meta["status_changed_at"] = now
        if current != new_status:
            history = list(meta.get("status_history") or [])[-(STATUS_HISTORY_KEEP - 1):]
            entry = {"at": now, "from": current, "to": new_status, "force": bool(force)}
            if by is not None:
                entry["by"] = by
            if note:
                entry["note"] = note
            meta.pop("auto_passed_at", None)
            cleared = {k: meta.pop(k) for k in _stamps_after(new_status) if meta.get(k)}
            if cleared:
                entry["cleared"] = cleared
            history.append(entry)
            meta["status_history"] = history
        if new_status == STATUS_APPLIED and not meta.get("applied_at"):
            meta["applied_at"] = now
        if new_status == STATUS_INTERVIEW and not meta.get("interview_at"):
            meta["interview_at"] = now
        if new_status == STATUS_REJECTED and not meta.get("rejected_at"):
            meta["rejected_at"] = now
            if not meta.get("applied_at"):
                meta["applied_at"] = now
        cur = self.conn.execute(
            "UPDATE jobs SET status = ?, last_seen_at = ?, metadata_json = ? "
            "WHERE base_url = ? AND ref_id = ? AND status IS ?",
            (new_status, now, json.dumps(meta, ensure_ascii=False), base_url, ref_id, current),
        )
        self.conn.commit()
        if cur.rowcount == 0:
            now_row = self.get(base_url, ref_id)
            raise StatusConflictError(now_row.get("status") if now_row else None, want or current)

    def set_status_bulk(self, keys: Iterable[tuple[str, str]], status: str, unlock: str = UNLOCK_NONE,
                        expected: Optional[dict[tuple[str, str], str]] = None,
                        by: Optional[str] = None) -> dict:
        """Set one status on many rows. Locked rows are kept and reported, never forced, unless unlock says so.

        unlock: "none" respects every lock (protected and Pending Review), "all" writes every row
        (the Unlock mode). Each request carries its own scope; the server keeps no unlock state.
        expected: per-row compare-and-set (Undo). A row still in its expected status is written even if
        locked; a row that changed since goes to "conflicts" and is not written.
        """
        if unlock not in UNLOCK_SCOPES:
            raise ValueError(f"unlock must be one of {UNLOCK_SCOPES}")
        target = normalize_status(status)
        expected = expected or {}
        out: dict[str, list] = {"updated": [], "unchanged": [], "kept_locked": [], "conflicts": [], "missing": []}
        for base_url, ref_id in keys:
            row = self.get(base_url, ref_id)
            key = {"base_url": base_url, "ref_id": ref_id}
            if row is None:
                out["missing"].append(key)
                continue
            current = row.get("status")
            if current == target:
                out["unchanged"].append(key)
                continue
            force = unlock == UNLOCK_ALL
            want = expected.get((base_url, ref_id))
            try:
                self.set_status(base_url, ref_id, target, force=force, expected=want, by=by)
            except StatusConflictError as error:
                out["conflicts"].append({**key, "status": error.current, "expected_status": error.expected})
                continue
            except ProtectedStatusError:
                out["kept_locked"].append({**key, "status": current})
                continue
            out["updated"].append({**key, "from_status": current, "to_status": target})
        return out

    def leave_queue(self, base_url: str, ref_id: str, to: Optional[str] = None) -> str:
        """Move a row out of In queue. to=None restores the status it held before it entered the queue
        (the "from" of the last history entry that went to In queue); a finished job passes to=Apply.
        Returns the new status. Refuses a row that is not In queue."""
        row = self.get(base_url, ref_id)
        if not row:
            raise KeyError(f"No row for {base_url!r} {ref_id!r}")
        if row.get("status") != STATUS_IN_QUEUE:
            raise ValueError(f"status is {row.get('status')}, not {STATUS_IN_QUEUE}")
        target = normalize_status(to) if to else None
        if target is None:
            hist = (row.get("metadata") or {}).get("status_history") or []
            prev = next((h.get("from") for h in reversed(hist) if h.get("to") == STATUS_IN_QUEUE), None)
            target = prev if prev and prev != STATUS_IN_QUEUE else STATUS_APPLY
        self.set_status(base_url, ref_id, target, by=BY_SYSTEM, expected=STATUS_IN_QUEUE)
        return target

    def promote_no_reply(self, now: Optional[datetime] = None) -> list[dict]:
        """Move Applied rows open longer than NO_REPLY_AFTER_DAYS to No Reply after applied. Returns the moved keys."""
        now = now or datetime.now(timezone.utc)
        moved = []
        for r in self.query_jobs(status=STATUS_APPLIED) + self.query_jobs(status=STATUS_NO_REPLY):
            applied, _ = applied_at_of(r)
            if not applied:
                continue
            days = (now - applied).days
            target = STATUS_AUTO_FILTERED if days > AUTO_FILTERED_AFTER_DAYS else STATUS_NO_REPLY
            if days > NO_REPLY_AFTER_DAYS and target != r["status"]:
                self.set_status(r["base_url"], r["ref_id"], target, force=True, by=BY_SYSTEM)
                moved.append({"base_url": r["base_url"], "ref_id": r["ref_id"]})
        return moved

    def auto_pass_stale(self, now: Optional[datetime] = None) -> list[dict]:
        """Move Pending Review rows older than AUTO_PASS_AFTER_DAYS to Passed. The row carries the marker
        auto_passed_at, so analyses do not read it as your "no". Returns the moved keys."""
        now = now or datetime.now(timezone.utc)
        moved = []
        for r in self.query_jobs(status=STATUS_REVIEWED):
            since = pending_since(r)
            if since and (now - since).days > AUTO_PASS_AFTER_DAYS:
                self.set_status(r["base_url"], r["ref_id"], STATUS_PASSED, force=True, by=BY_SYSTEM,
                                note=f"auto, {AUTO_PASS_AFTER_DAYS} days")
                self.merge_metadata(r["base_url"], r["ref_id"], {"auto_passed_at": now.isoformat()})
                moved.append({"base_url": r["base_url"], "ref_id": r["ref_id"]})
        return moved

    def find_by_ref_id(self, ref_id: str, cluster: Optional[str] = None) -> list[dict]:
        """Match score-pack rows back to the registry. ref_id is usually enough."""
        rid = str(ref_id or "").strip()
        if not rid:
            return []
        like = f"%{rid}%"
        args: list[Any] = [rid, like, like]
        sql = """
            SELECT * FROM jobs
             WHERE ref_id = ?
                OR instr(ifnull(link, ''), ?) > 0
                OR instr(ifnull(base_url, ''), ?) > 0
        """
        if cluster:
            sql += " AND cluster = ?"
            args.append(normalize_cluster(cluster))
        rows = self.conn.execute(sql, args).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def find_by_title_company(self, title: str, company: str = "") -> list[dict]:
        title = (title or "").strip()
        company = (company or "").strip()
        if not title:
            return []
        if company:
            rows = self.conn.execute(
                """
                SELECT * FROM jobs
                 WHERE lower(trim(title)) = lower(trim(?))
                   AND lower(trim(company)) = lower(trim(?))
                """,
                (title, company),
            ).fetchall()
            if rows:
                return [self._row_to_dict(r) for r in rows]
        rows = self.conn.execute(
            "SELECT * FROM jobs WHERE lower(trim(title)) = lower(trim(?))",
            (title,),
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def count_jobs(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()
        return int(row["n"] if row else 0)

    FOLLOW_UP_NOTE_MAX = 500

    def set_follow_up(self, base_url: str, ref_id: str, on: Optional[str], note: str = "",
                      followed_up: bool = False) -> dict:
        """Set or clear your next follow-up date (YYYY-MM-DD) and note on one row. Status and locks stay as they
        are: the follow-up is a reminder, not a status. on=None and an empty note clear both.
        followed_up=True records that you sent a follow-up now (followed_up_at, kept in follow_up_log)."""
        if on is not None:
            date.fromisoformat(on)
        note = (note or "").strip()
        if len(note) > self.FOLLOW_UP_NOTE_MAX:
            raise ValueError(f"note is longer than {self.FOLLOW_UP_NOTE_MAX} characters")
        row = self.get(base_url, ref_id)
        if not row:
            raise KeyError(f"No row for {base_url!r} {ref_id!r}")
        meta = dict(row.get("metadata") or {})
        if followed_up:
            now = utc_now_iso()
            meta["followed_up_at"] = now
            meta["follow_up_log"] = (list(meta.get("follow_up_log") or []) + [{"at": now, "note": note}])[-20:]
        for key, value in (("follow_up_on", on), ("follow_up_note", note or None)):
            if value is None:
                meta.pop(key, None)
            else:
                meta[key] = value
        self.conn.execute("UPDATE jobs SET metadata_json = ? WHERE base_url = ? AND ref_id = ?",
                          (json.dumps(meta, ensure_ascii=False), base_url, ref_id))
        self.conn.commit()
        return {"follow_up_on": meta.get("follow_up_on"), "follow_up_note": meta.get("follow_up_note"),
                "followed_up_at": meta.get("followed_up_at")}

    def merge_metadata(
        self,
        base_url: str,
        ref_id: str,
        patch: dict,
        status: Optional[str] = None,
    ) -> bool:
        """Shallow-merge keys into metadata_json. Optionally set status."""
        row = self.get(base_url, ref_id)
        if not row:
            return False
        current = row.get("status")
        if status_blocks_score_write(current):
            score_keys = set(self.SCORE_META_KEYS) | {k for k in (patch or {}) if str(k).startswith("score_")}
            if any(k in score_keys for k in (patch or {})) or status:
                raise ProtectedStatusError(
                    f"status={current} is locked; refused score/status patch on {ref_id}."
                )
        if status and status_blocks_status_write(current):
            raise ProtectedStatusError(
                f"status={current} is locked; refused status write on {ref_id}."
            )
        meta = dict(row.get("metadata") or {})
        meta.update(patch or {})
        now = utc_now_iso()
        if status:
            status = normalize_status(status)
        if status:
            self.conn.execute(
                """
                UPDATE jobs
                   SET metadata_json = ?, status = ?, last_seen_at = ?
                 WHERE base_url = ? AND ref_id = ?
                """,
                (json.dumps(meta, ensure_ascii=False), status, now, base_url, ref_id),
            )
        else:
            self.conn.execute(
                """
                UPDATE jobs
                   SET metadata_json = ?, last_seen_at = ?
                 WHERE base_url = ? AND ref_id = ?
                """,
                (json.dumps(meta, ensure_ascii=False), now, base_url, ref_id),
            )
        self.conn.commit()
        return True

    def set_financial_services(self, base_url: str, ref_id: str, value: Optional[bool]) -> None:
        """True / False / None (unknown). Needs the column: run migrate_add_financial_services.py --apply."""
        stored = None if value is None else int(bool(value))
        self.conn.execute(
            "UPDATE jobs SET is_financial_services = ? WHERE base_url = ? AND ref_id = ?",
            (stored, base_url, ref_id),
        )
        self.conn.commit()

    SCORE_META_KEYS = (
        "score",
        "score_decision",
        "score_reason",
        "score_lane",
        "score_signals",
        "score_source_file",
    )

    def reset_llm_scores(self, status: str = "New") -> int:
        """
        Strip LLM score fields from metadata_json and set status back
        to the pre-import value (default New). Listing content is kept.
        """
        rows = self.conn.execute("SELECT base_url, ref_id, metadata_json, status FROM jobs").fetchall()
        n = 0
        now = utc_now_iso()
        for row in rows:
            if status_blocks_status_write(row["status"]) or status_blocks_score_write(row["status"]):
                continue
            try:
                meta = json.loads(row["metadata_json"] or "{}")
            except json.JSONDecodeError:
                meta = {}
            touched = row["status"] != status
            for key in list(meta.keys()):
                if key in self.SCORE_META_KEYS or key.startswith("score_"):
                    meta.pop(key, None)
                    touched = True
            if not touched:
                continue
            self.conn.execute(
                """
                UPDATE jobs
                   SET metadata_json = ?, status = ?, last_seen_at = ?
                 WHERE base_url = ? AND ref_id = ?
                """,
                (json.dumps(meta, ensure_ascii=False), status, now, row["base_url"], row["ref_id"]),
            )
            n += 1
        self.conn.commit()
        return n


    def _job_to_record(
        self,
        job: dict,
        status: str,
        extra_metadata: Optional[dict],
    ) -> dict:
        source = job.get("source") or ""
        link = job.get("link") or ""
        ref_id, base_url = parse_job_identity(link, source)
        if not ref_id or not base_url:
            raise ValueError(f"Cannot build PK from link={link!r} source={source!r}")

        known = {
            "source",
            "title",
            "company",
            "location",
            "link",
            "description",
            "status",
        }
        meta = {k: v for k, v in job.items() if k not in known}
        if extra_metadata:
            meta.update(extra_metadata)
        meta.setdefault("pk", primary_key(base_url, ref_id))

        now = utc_now_iso()
        return {
            "base_url": base_url,
            "ref_id": ref_id,
            "cluster": normalize_cluster(source),
            "source": source,
            "title": job.get("title") or "",
            "company": job.get("company") or "",
            "location": job.get("location") or "",
            "link": link,
            "description": job.get("description") or "",
            "status": status,
            "first_seen_at": now,
            "last_seen_at": now,
            "metadata_json": json.dumps(meta, ensure_ascii=False),
        }

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        try:
            d["metadata"] = json.loads(d.pop("metadata_json") or "{}")
        except json.JSONDecodeError:
            d["metadata"] = {}
        return d


def _jd_backing_off(row: dict, now: datetime) -> bool:
    """True when the ad was tried less than JD_BACKOFF_MINUTES * 2**(attempts - 1) minutes ago."""
    last, n = row.get("jd_last_attempt_at"), int(row.get("jd_attempts") or 0)
    if not last or n < 1:
        return False
    try:
        then = datetime.fromisoformat(last)
    except ValueError:
        return False
    return now < then + timedelta(minutes=JD_BACKOFF_MINUTES * 2 ** (n - 1))


def jd_summary(conn: sqlite3.Connection) -> dict:
    """Counts of ads with no usable description: {"missing", "pending", "gave_up", "by_source": {source: n}, "by_error": {...}}.

    Works on a read-only connection and on a database from before jd_fetch (no table: every missing ad is pending).
    """
    try:
        rows = conn.execute(
            "SELECT j.source AS source, COALESCE(f.state, 'pending') AS state, f.last_error AS err, COUNT(*) AS n "
            "FROM jobs j LEFT JOIN jd_fetch f ON f.base_url = j.base_url AND f.ref_id = j.ref_id "
            f"WHERE {_JD_MISSING} AND COALESCE(f.state, 'pending') != 'ok' GROUP BY 1, 2, 3", (MIN_JD_CHARS,)).fetchall()
    except sqlite3.OperationalError:
        rows = [(r[0], "pending", None, r[1]) for r in conn.execute(
            f"SELECT j.source, COUNT(*) FROM jobs j WHERE {_JD_MISSING} GROUP BY 1", (MIN_JD_CHARS,))]
    out: dict = {"missing": 0, "pending": 0, "gave_up": 0, "by_source": {}, "by_error": {}}
    for source, state, err, n in rows:
        out["missing"] += n
        out[state] += n
        out["by_source"][source or "?"] = out["by_source"].get(source or "?", 0) + n
        if err:
            out["by_error"][err] = out["by_error"].get(err, 0) + n
    return out



def filter_unseen(jobs: list[dict], db: JobDB, cluster: str) -> list[dict]:
    """
    Load verification list for `cluster`, return only jobs whose ref_id
    is not already in the DB. Known hits get last_seen bumped.
    """
    seen = db.load_ref_ids(cluster)
    fresh = []
    for job in jobs:
        ref_id, base_url = parse_job_identity(job.get("link") or "", job.get("source") or cluster)
        if not ref_id:
            print(f"[job_db] skip unparseable link: {job.get('link')}")
            continue
        if ref_id in seen:
            db.touch(base_url, ref_id)
            print(f"[{cluster}] skip known ref_id={ref_id}")
            continue
        fresh.append(job)
    return fresh


def register_new(jobs: list[dict], db: JobDB, status: str = "New") -> int:
    n = 0
    for job in jobs:
        db.register(job, status=status)
        ref_id, _ = parse_job_identity(job.get("link") or "", job.get("source") or "")
        print(f"[{job.get('source')}] registered New ref_id={ref_id}  {job.get('title')}")
        n += 1
    return n


if __name__ == "__main__":
    samples = [
        {
            "source": "LinkedIn",
            "title": "Head of Transformation",
            "company": "MUFG Pension & Market Services",
            "location": "Sydney, New South Wales, Australia",
            "link": "https://au.linkedin.com/jobs/view/head-of-transformation-at-mufg-pension-market-services-4466799770?position=1&pageNum=0&refId=jws2WYyvOCE6OzBW%2BG98gA%3D%3D&trackingId=rgrr%2Bdy%2BLYtG8FaoS8TFtg%3D%3D",
            "description": "sample",
        },
        {
            "source": "Seek",
            "title": "Head of Transformation",
            "company": "MUFG Corporate Markets Service Co Pty",
            "location": "Sydney NSW",
            "link": "https://www.seek.com.au/job/94599919",
            "description": "sample",
        },
        {
            "source": "eFinancialCareers",
            "title": "Manager, Risk Transformation (18-month max term)",
            "company": "Australian Securities Exchange",
            "location": "Sydney, Australia",
            "link": "https://www.efinancialcareers.com.au/jobs-Australia-Sydney-Manager_Risk_Transformation_18-month_max_term.id24790724",
            "description": "sample",
        },
    ]

    demo = Path("/tmp/jobs_demo.sqlite")
    if demo.exists():
        demo.unlink()

    with JobDB(demo) as db:
        print("identities:")
        for j in samples:
            ref, base = parse_job_identity(j["link"], j["source"])
            print(f"  {j['source']:20} ref_id={ref}  base_url={base}")

        print("\nfirst pass:", db.ingest_many(samples))
        print("second pass (should all skip):", db.ingest_many(samples))
        print("linkedin refs:", db.load_ref_ids("linkedin"))
        print("rows:", len(db.list_jobs()))
        for row in db.list_jobs():
            print(f"  {row['cluster']:18} {row['ref_id']:12} {row['status']:5} {row['title']}")
