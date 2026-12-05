#!/usr/bin/env python3
"""
One-click run: scrape every search card in parallel, pack, score, archive.

    python pipeline.py run-all
    python pipeline.py run-all --resume <run_id>

A run is one row in the pipeline_runs table of jobs.sqlite. Its state moves
queued -> scraping -> exporting -> scoring -> done, or to failed at any step.
Each step reads what earlier attempts left on disk and in the database and
does only the rest, so a resume after a crash or a failure is safe.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from job_db import LEGACY_PACK_CUT, MIN_JD_CHARS, PROTECTED_STATUSES, SCORE_MOVABLE, SEMI_PROTECTED_STATUSES, JobDB, normalize_status, resolve_db_path
from pipeline import LOG_DIR, PACK_DIR, SLICE, _ensure_dirs, _pack_row
import jd_refetch
import run_log

ROOT = Path(__file__).resolve().parent
SCRAPER = ROOT / "job_scraper.py"
SCORER = ROOT / "jev_scorer.py"
ARCHIVE_DIR = PACK_DIR / "OLD"
STATS_DIR = PACK_DIR / "STATS"
SCORER_PROGRESS = PACK_DIR / "scoring_progress.json"

CATEGORIES = {
    "Bank-only": "banks",
    "ANZSCO 224712": "ANZSCO 224712",
    "AI Enablement": "AI Enablement",
}
SCORE_STATUSES = ["New", "Apply", "Watch"]
assert set(SCORE_STATUSES) == SCORE_MOVABLE
LOCKED_STATUSES = PROTECTED_STATUSES | SEMI_PROTECTED_STATUSES


def parse_statuses(raw: str | list[str] | None) -> list[str]:
    """The statuses to pack, in SCORE_STATUSES order. None or empty means the default. Raises ValueError."""
    items = raw.split(",") if isinstance(raw, str) else list(raw or [])
    items = [i for i in (str(x).strip() for x in items) if i]
    if not items:
        return list(SCORE_STATUSES)
    picked = set()
    for item in items:
        status = normalize_status(item)
        if status in LOCKED_STATUSES:
            raise ValueError(f"{status} is locked; a score import never moves it. Use: {', '.join(SCORE_STATUSES)}")
        if status not in SCORE_STATUSES:
            raise ValueError(f"{status} is not scored; a score import keeps it. Use: {', '.join(SCORE_STATUSES)}")
        picked.add(status)
    return [s for s in SCORE_STATUSES if s in picked]
STREAM_ATTEMPTS = 2
TERMINAL = ("done", "failed")
INTERRUPTED = "interrupted: the API or process stopped"
HEARTBEAT_S = 30
HEARTBEAT_STALE_S = 600

SCHEMA = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id       TEXT PRIMARY KEY,
    state        TEXT NOT NULL,
    pid          INTEGER,
    started_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    finished_at  TEXT,
    error        TEXT,
    options_json TEXT NOT NULL,
    detail_json  TEXT NOT NULL
);
"""


class StepFailed(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Run:
    run_id: str
    options: dict
    state: str = "queued"
    pid: int = 0
    started_at: str = field(default_factory=_now)
    updated_at: str = ""
    finished_at: str = ""
    error: str = ""
    detail: dict = field(default_factory=dict)

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Run":
        return cls(
            run_id=row["run_id"],
            options=json.loads(row["options_json"]),
            state=row["state"],
            pid=row["pid"] or 0,
            started_at=row["started_at"],
            updated_at=row["updated_at"],
            finished_at=row["finished_at"] or "",
            error=row["error"] or "",
            detail=json.loads(row["detail_json"]),
        )


class RunStore:
    """The orchestrator process is the only writer of its run row."""

    def __init__(self, db_path: str | Path | None = None):
        self.conn = sqlite3.connect(resolve_db_path(db_path), timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def save(self, run: Run) -> None:
        run.updated_at = _now()
        self.conn.execute(
            "INSERT OR REPLACE INTO pipeline_runs VALUES (?,?,?,?,?,?,?,?,?)",
            (
                run.run_id, run.state, run.pid, run.started_at, run.updated_at,
                run.finished_at, run.error, json.dumps(run.options), json.dumps(run.detail),
            ),
        )

    def get(self, run_id: str) -> Run | None:
        row = self.conn.execute("SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)).fetchone()
        return Run.from_row(row) if row else None

    def latest(self, n: int = 10) -> list[Run]:
        rows = self.conn.execute(
            "SELECT * FROM pipeline_runs ORDER BY started_at DESC, run_id DESC LIMIT ?", (n,)
        ).fetchall()
        return [Run.from_row(r) for r in rows]

    def claim(self, options: dict, resume_id: str | None) -> Run:
        """Pick the run this process drives. One live run at a time; a run whose owner died is marked failed."""
        reap_interrupted(self)
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            row = self.conn.execute(
                "SELECT * FROM pipeline_runs WHERE state NOT IN (?, ?) ORDER BY started_at DESC LIMIT 1",
                TERMINAL,
            ).fetchone()
            active = Run.from_row(row) if row else None
            if active and owner_alive(active):
                raise SystemExit(f"Run {active.run_id} is still {active.state} (pid {active.pid}). Wait for it.")
            if active:
                _mark_interrupted(active)
                self.save(active)
            if resume_id:
                run = self.get(resume_id)
                if run is None:
                    raise SystemExit(f"No run {resume_id}.")
                if run.state == "done":
                    raise SystemExit(f"Run {resume_id} is already done.")
            else:
                stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
                run = Run(run_id=f"{stamp}_{uuid.uuid4().hex[:4]}", options=options)
            run.pid = os.getpid()
            if os.environ.get("JOB_LAUNCH_LOG"):
                run.detail["launch_log"] = os.environ["JOB_LAUNCH_LOG"]
            run.error = ""
            run.finished_at = ""
            run.detail["heartbeat_s"] = HEARTBEAT_S
            self.save(run)
            self.conn.execute("COMMIT")
            return run
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False

    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False

        try:
            exit_code = wintypes.DWORD()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return exit_code.value == STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)

    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def owner_alive(run: Run, now: float | None = None) -> bool:
    """The process that claimed the run still runs it: its pid is alive and, if it beats, its heartbeat is fresh."""
    if not _pid_alive(run.pid):
        return False
    if not run.detail.get("heartbeat_s"):
        return True
    try:
        beat = datetime.fromisoformat(run.updated_at).timestamp()
    except ValueError:
        return True
    return (now if now is not None else time.time()) - beat < HEARTBEAT_STALE_S


def _mark_interrupted(run: Run) -> None:
    run.detail["failed_step"] = run.state
    run.detail["interrupted_pid"] = run.pid
    run.error = INTERRUPTED
    run.state = "failed"
    run.finished_at = _now()


def reap_interrupted(store: RunStore) -> list[str]:
    """Mark every unfinished run whose owner is gone as failed, with a run_outcome fail check.

    The write is a compare-and-set on (state, pid, updated_at): a run that moved on, finished, or was
    claimed again by a resume since the read is left alone. Returns the run ids it marked.
    """
    rows = store.conn.execute(
        f"SELECT * FROM pipeline_runs WHERE state NOT IN ({','.join('?' * len(TERMINAL))})", TERMINAL
    ).fetchall()
    reaped = []
    for row in rows:
        run = Run.from_row(row)
        if owner_alive(run):
            continue
        seen_state, seen_pid, seen_at = run.state, run.pid, run.updated_at
        _mark_interrupted(run)
        run.updated_at = _now()
        cur = store.conn.execute(
            "UPDATE pipeline_runs SET state = ?, updated_at = ?, finished_at = ?, error = ?, detail_json = ? "
            "WHERE run_id = ? AND state = ? AND pid IS ? AND updated_at = ?",
            (run.state, run.updated_at, run.finished_at, run.error, json.dumps(run.detail),
             run.run_id, seen_state, row["pid"], seen_at),
        )
        if cur.rowcount != 1:
            continue
        reaped.append(run.run_id)
        print(f"[run {run.run_id}] failed: {INTERRUPTED} (pid {seen_pid}, during {seen_state})")
        _save_checks(run, store, outcome=True)
    return reaped


def _save_checks(run: Run, store: RunStore, outcome: bool) -> None:
    """outcome=True: the run_outcome fail row for a run that never reached its own health checks.
    outcome=False: clear the run's checks, because it is running again and they describe the old attempt."""
    try:
        import run_health
    except ImportError:
        return
    db = store.conn.execute("PRAGMA database_list").fetchone()["file"]
    conn = run_health.connect(db)
    try:
        checks = [run_health.run_outcome(run.state, run.detail.get("failed_step"), run.error)] if outcome else []
        run_health.save(conn, run.run_id, checks, [], set())
    finally:
        conn.close()


def live_run(store: RunStore) -> Run | None:
    """The newest unfinished run, if the process that owns it is still alive."""
    for run in store.latest(1):
        if run.state not in TERMINAL and owner_alive(run):
            return run
    return None


class _Heartbeat:
    """Writes the run's updated_at every HEARTBEAT_S from its own connection while the steps run."""

    def __init__(self, run: Run, db_path: str | Path | None):
        self.run_id, self.pid, self.db = run.run_id, run.pid, resolve_db_path(db_path)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._beat, name=f"heartbeat-{run.run_id}", daemon=True)

    def _beat(self) -> None:
        while not self.stop.wait(HEARTBEAT_S):
            try:
                conn = sqlite3.connect(self.db, timeout=30, isolation_level=None)
                try:
                    conn.execute("UPDATE pipeline_runs SET updated_at = ? WHERE run_id = ? AND pid = ? AND state NOT IN (?, ?)",
                                 (_now(), self.run_id, self.pid, *TERMINAL))
                finally:
                    conn.close()
            except sqlite3.Error as error:
                print(f"[run {self.run_id}] heartbeat skipped: {error}")

    def __enter__(self) -> "_Heartbeat":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop.set()
        self.thread.join(timeout=5)


def _db(run: Run) -> Path:
    """The run's one database. Every child process gets it explicitly (--db or JOB_DB_PATH)."""
    return resolve_db_path(run.options.get("db"))


def _log(run: Run) -> run_log.RunLog:
    return run_log.RunLog(_db(run), run.run_id)


def card_progress(log_path: str | Path) -> dict:
    """Last PROGRESS_JSON payload the scraper printed into this log."""
    last: dict = {}
    try:
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("PROGRESS_JSON "):
                    try:
                        last = json.loads(line[len("PROGRESS_JSON "):])
                    except json.JSONDecodeError:
                        pass
    except FileNotFoundError:
        pass
    return last


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")



async def _scrape_card(run: Run, store: RunStore, name: str, gate: asyncio.Semaphore) -> None:
    card = run.detail["streams"][name]
    opts = run.options
    log = LOG_DIR / f"run_{run.run_id}_{_slug(name)}.log"
    cmd = [
        sys.executable, str(SCRAPER),
        "--week", CATEGORIES[name],
        "--limit", str(opts["limit"]),
        "--headless",
        "--db", str(_db(run)),
    ]
    if opts.get("boards"):
        cmd += ["--boards", opts["boards"]]
    if opts.get("max_queries"):
        cmd += ["--max-queries", str(opts["max_queries"])]
    async with gate:
        while card["attempts"] < STREAM_ATTEMPTS:
            card.update(state="running", attempts=card["attempts"] + 1, log=str(log.relative_to(ROOT)))
            store.save(run)
            started = time.monotonic()
            started_at = _now()
            with log.open("a", encoding="utf-8") as fh:
                fh.write(f"\n=== attempt {card['attempts']}: {' '.join(cmd)}\n")
                fh.flush()
                proc = await asyncio.create_subprocess_exec(
                    *cmd, cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT,
                    env={**os.environ, "PYTHONUNBUFFERED": "1"},
                )
                rc = await proc.wait()
            summary = card_progress(log)
            commits = summary.get("commits") or {}
            card.update(
                rc=rc,
                seconds=round(time.monotonic() - started, 1),
                new_jobs=summary.get("inserted", summary.get("new_jobs", 0)),
                found=summary.get("found", summary.get("new_jobs", 0)),
                duplicates=int(commits.get("soft_dupe", 0)) + int(commits.get("parallel_dupe", 0)),
                refetched=int(commits.get("refetch", 0)),
                database=summary.get("database"),
                board_failures=summary.get("failures", []),
                state="ok" if rc == 0 else "failed",
            )
            store.save(run)
            rl = _log(run)
            rl.event("scrape", f"{name}: attempt {card['attempts']} exit {rc}, found {card['found']}, inserted {card['new_jobs']}, "
                     f"duplicates skipped {card['duplicates']}, descriptions refetched {card['refetched']}",
                     level="info" if rc == 0 else "error", card=name, attempt=card["attempts"], rc=rc, found=card["found"],
                     inserted=card["new_jobs"], duplicates=card["duplicates"], refetched=card["refetched"],
                     seconds=card["seconds"], database=card["database"], board_failures=card["board_failures"],
                     started_at=started_at)
            found_by_query = summary.get("by_query") or {}
            for query, got in (summary.get("by_query_commits") or {}).items():
                rl.event("scrape", f"{name} / {query}: found {found_by_query.get(query, sum(got.values()))}, "
                         f"inserted {got.get('inserted', 0)}", card=name, query=query,
                         found=found_by_query.get(query, sum(got.values())), **got)
            if card["database"] and Path(card["database"]).resolve() != _db(run).resolve():
                rl.event("scrape", f"{name} wrote to {card['database']}, not the run database {_db(run)}", level="error", card=name)
            rl.attach("scrape", f"{name} attempt {card['attempts']}", log)
            if rc == 0:
                return


def step_scrape(run: Run, store: RunStore) -> None:
    streams = run.detail.setdefault("streams", {})
    todo = []
    for name in run.options["categories"]:
        card = streams.setdefault(name, {"state": "pending", "attempts": 0})
        if card["state"] != "ok":
            card["attempts"] = 0
            todo.append(name)
    if not todo:
        return
    rl = _log(run)
    rl.event("scrape", f"scraping {len(todo)} card(s) into {_db(run)}: {', '.join(todo)}", cards=todo, database=str(_db(run)))
    for stray in (ROOT / "database" / "jobs.sqlite", ROOT / "data" / "jobs.sqlite"):
        if stray.exists() and stray.resolve() != _db(run).resolve():
            rl.event("scrape", f"another jobs database exists at {stray}; this run does not use it", level="warn", stray=str(stray))
    db = JobDB(resolve_db_path(run.options.get("db")))
    try:
        if n := db.flag_cut_descriptions():
            print(f"[scrape] flagged {n} ad(s) cut to {LEGACY_PACK_CUT} characters; the scrape fetches them again")
    finally:
        db.close()

    async def _all() -> None:
        gate = asyncio.Semaphore(run.options["parallel"])
        await asyncio.gather(*(_scrape_card(run, store, name, gate) for name in todo))

    asyncio.run(_all())
    step_refetch_missing_jd(run)
    failed = [n for n in run.options["categories"] if streams[n]["state"] != "ok"]
    if failed and len(failed) == len(run.options["categories"]):
        raise StepFailed(f"every scrape card failed: {', '.join(failed)}")
    if failed:
        print(f"[scrape] continuing without {', '.join(failed)}; rows from the other cards are in the database")


def step_refetch_missing_jd(run: Run) -> dict | None:
    """After the cards: ask the boards again for every ad saved with no description (see jd_refetch.py).

    It includes ads from earlier runs, so one run fixes the gaps of the last ones. It never fails the run:
    an ad that stays empty keeps its attempt count and is tried again in the next run, up to the cap.
    """
    rl = _log(run)
    lines: list[str] = []
    try:
        summary = jd_refetch.run(resolve_db_path(run.options.get("db")), headless=True, log=lines.append)
    except Exception as e:
        rl.event("scrape", f"re-fetch of ads without a description failed: {e}", level="warn")
        return None
    run.detail["jd_refetch"] = summary
    if not summary["candidates"]:
        left = summary["still_missing"]
        rl.event("scrape", "no ad is due for a description re-fetch" + (
                 f"; {left} ad(s) still have none (waiting out the backoff, or gave up)" if left else ""),
                 level="warn" if left else "info", still_missing=left)
        return summary
    bad = summary["still_missing"]
    rl.event("scrape", jd_refetch.summary_line(summary), level="warn" if bad else "info",
             **{k: v for k, v in summary.items() if k in ("candidates", "tried", "succeeded", "failed", "gave_up",
                                                         "unsupported", "skipped_blocked", "still_missing", "errors", "by_source")})
    log = LOG_DIR / f"run_{run.run_id}_jd_refetch.log"
    log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rl.attach("scrape", "description re-fetch", log)
    return summary



def _waiting_packs() -> list[Path]:
    """Pack files the scorer would still pick up from exports/packs."""
    return [
        p for p in PACK_DIR.glob("*.json")
        if p.name != SCORER_PROGRESS.name and not p.name.startswith("latest")
    ]


def pack_candidates(db_path: str | Path | None, statuses: list[str], max_jobs: int = 0,
                    held_back: list[dict] | None = None) -> tuple[list[dict], int, int]:
    """The rows a run would pack now: (rows to pack, rows with those statuses, rows already in a waiting pack).

    Rows in a pack still waiting in exports/packs are left out, and max_jobs caps the rest. A row with no
    description that a re-fetch can still try is held back, not scored as "unknown"; it goes into the
    held_back list when one is given. A row that gave up is packed: JEV marks it unknown. The Runs page
    count (GET /api/runs/pack-preview) and step_export both call this, so the count is what a run packs.
    """
    in_flight: set[str] = set()
    for path in _waiting_packs():
        try:
            in_flight.update(str(job.get("ref_id")) for job in json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, AttributeError, TypeError, OSError):
            continue
    db = JobDB(resolve_db_path(db_path))
    try:
        rows = db.query_jobs(status=statuses)
        waiting = {(r["base_url"], r["ref_id"]) for r in db.jd_missing_rows(respect_backoff=False)}
    finally:
        db.close()
    held = [r for r in rows if (r.get("base_url"), r.get("ref_id")) in waiting]
    if held_back is not None:
        held_back.extend(held)
    rows = [r for r in rows if (r.get("base_url"), r.get("ref_id")) not in waiting]
    eligible = [r for r in rows if str(r.get("ref_id")) not in in_flight]
    skipped = len(rows) - len(eligible)
    if max_jobs:
        eligible = eligible[:max_jobs]
    return eligible, len(rows), skipped


def step_export(run: Run, store: RunStore) -> None:
    if "packs" in run.detail:
        return
    for stale in PACK_DIR.glob(f"run_{run.run_id}_*.json"):
        stale.unlink()
    statuses = run.options.get("statuses") or SCORE_STATUSES
    held: list[dict] = []
    eligible, total, skipped = pack_candidates(run.options.get("db"), statuses, run.options.get("max_jobs") or 0, held)
    pack = [_pack_row(r) for r in eligible]
    names = []
    for i in range(0, len(pack), SLICE):
        chunk = pack[i : i + SLICE]
        name = f"run_{run.run_id}_s{i // SLICE + 1}_n{len(chunk)}.json"
        tmp = PACK_DIR / f".{name}.tmp"
        tmp.write_text(json.dumps(chunk, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(PACK_DIR / name)
        names.append(name)
    run.detail.update(
        packs=names,
        packed_jobs=len(pack),
        eligible_jobs=total,
        already_in_other_packs=skipped,
        pack_statuses=list(statuses),
        held_back_no_description=len(held),
    )
    if held:
        by_source: dict[str, int] = {}
        for r in held:
            by_source[r.get("source") or "?"] = by_source.get(r.get("source") or "?", 0) + 1
        _log(run).event("pack", f"{len(held)} job(s) have no description (under {MIN_JD_CHARS} characters) and are not packed: "
                        f"the re-fetch tries them again next session; after the attempt cap they are packed and JEV marks them unknown",
                        level="warn", held_back=len(held), by_source=by_source)
    by_status: dict[str, int] = {}
    this_run = 0
    for r in eligible:
        by_status[r.get("status") or "?"] = by_status.get(r.get("status") or "?", 0) + 1
        this_run += str(r.get("first_seen_at") or "") >= run.started_at
    _log(run).event("pack", f"packed {len(pack)} job(s) in {len(names)} pack(s) from {_db(run)}: {total} {'/'.join(statuses)} "
                    f"in the database, {skipped} already in a waiting pack, {this_run} first seen during this run",
                    packed=len(pack), packs=names, eligible=total, already_in_other_packs=skipped,
                    by_status=by_status, first_seen_this_run=this_run, statuses=list(statuses))



def _archived(name: str) -> bool:
    stem = Path(name).stem
    return (ARCHIVE_DIR / name).exists() or any(ARCHIVE_DIR.glob(f"{stem}_*.json"))


def scorer_preflight() -> list[str]:
    """Problems that stop the JEV scorer before it starts. Empty list means it can run."""
    try:
        import jev_key
        import jev_scorer  # noqa: F401 - imports typesafe_sdk
    except Exception as error:
        return [f"cannot import the scorer: {error}"]
    if not jev_key.load():
        return ["set TYPESAFE_API_KEY or JEV_API_KEY (environment or .env)"]
    return []


def _queue_for_scorer(others: list[str], names: list[str]) -> None:
    """Rewrite the scorer's progress file: every other pack still waiting in exports/packs, then ours.

    step_export left jobs out of our packs when another waiting pack already held them,
    so those packs must be scored too.
    """
    packs = others + list(names)
    SCORER_PROGRESS.write_text(
        json.dumps({"packs": packs, "completed": [], "started_at": _now()}, indent=2), encoding="utf-8"
    )


def _imported_jobs(db_path: str | None, names: list[str]) -> int:
    csv_names = [f"{Path(n).stem}_fit_anzsco.csv" for n in names]
    if not csv_names:
        return 0
    conn = sqlite3.connect(resolve_db_path(db_path), timeout=30)
    try:
        marks = ",".join("?" * len(csv_names))
        return conn.execute(
            f"SELECT COUNT(*) FROM jobs WHERE json_extract(metadata_json, '$.fit_224712_file') IN ({marks})",
            csv_names,
        ).fetchone()[0]
    finally:
        conn.close()


STEP_EVENT = {"scraping": "scrape", "exporting": "pack", "scoring": "score"}


def _utc(local_iso: object) -> str | None:
    """A stats file's written_at (local time, no offset) as UTC ISO, like run_events.ts. None when absent or bad."""
    if not isinstance(local_iso, str) or not local_iso:
        return None
    try:
        t = datetime.fromisoformat(local_iso)
    except ValueError:
        return None
    return (t if t.tzinfo else t.astimezone()).astimezone(timezone.utc).isoformat(timespec="seconds")


def _read_stats(name: str) -> dict:
    try:
        return json.loads((STATS_DIR / f"{Path(name).stem}.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def step_score(run: Run, store: RunStore) -> None:
    names = run.detail.get("packs") or []
    pending = [n for n in names if not _archived(n)]
    others = sorted(p.name for p in _waiting_packs() if p.name not in names)
    if pending or others:
        missing = [n for n in pending if not (PACK_DIR / n).exists()]
        if missing:
            raise StepFailed(f"pack file(s) gone from exports/packs and not archived: {', '.join(missing)}")
        problems = scorer_preflight()
        if problems:
            raise StepFailed("scorer cannot start: " + "; ".join(problems))
        _queue_for_scorer(others, pending)
        log = LOG_DIR / f"run_{run.run_id}_score.log"
        run.detail["scoring"] = {"log": str(log.relative_to(ROOT)), "state": "running"}
        store.save(run)
        started = time.monotonic()
        with log.open("a", encoding="utf-8") as fh:
            rc = subprocess.call(
                [sys.executable, str(SCORER)], cwd=str(ROOT), stdout=fh, stderr=subprocess.STDOUT,
                env={**os.environ, "PYTHONUNBUFFERED": "1", "JEV_RUN_ID": run.run_id, "JOB_DB_PATH": str(_db(run))},
            )
        run.detail["scoring"].update(rc=rc, seconds=round(time.monotonic() - started, 1))
        rl = _log(run)
        stats = {name: _read_stats(name) for name in others + pending}
        for name, st in stats.items():
            if not st:
                rl.event("score", f"{name}: no stats file; the scorer did not finish it", level="error", pack=name)
                continue
            rl.event("score", f"{name}: {st.get('scored', 0)} of {st.get('packed', 0)} scored, decisions {st.get('decisions')}, "
                     f"JEV errors {sum((st.get('errors') or {}).values())}",
                     level="warn" if st.get("errors") else "info", pack=name, packed=st.get("packed"), scored=st.get("scored"),
                     decisions=st.get("decisions"), errors=st.get("errors"), done_at=_utc(st.get("written_at")))
        for name, st in stats.items():
            imp = st.get("imported") or {}
            if not imp:
                continue
            rl.event("import", f"{name}: updated {imp.get('updated', 0)}, already same {imp.get('same', 0)}, "
                     f"kept unscored {imp.get('unscored', 0)}, locked {imp.get('locked', 0)}, missing {imp.get('missing', 0)}, "
                     f"bad {imp.get('bad', 0)} into {st.get('imported_db') or 'an unrecorded database'}",
                     level="warn" if imp.get("missing") or imp.get("bad") else "info",
                     pack=name, database=st.get("imported_db"), **imp)
            if st.get("imported_db") and Path(st["imported_db"]).resolve() != _db(run).resolve():
                rl.event("import", f"{name} was imported into {st['imported_db']}, not the run database {_db(run)}",
                         level="error", pack=name)
        rl.attach("score", "JEV scorer", log)
    left = [n for n in names if not _archived(n)]
    scoring = run.detail.setdefault("scoring", {})
    scoring.update(
        archived=len(names) - len(left),
        not_archived=left,
        other_packs_queued=others,
        other_packs_left=[n for n in others if not _archived(n)],
        imported_jobs=_imported_jobs(run.options.get("db"), names),
        state="ok" if not left else "failed",
    )
    store.save(run)
    if left:
        raise StepFailed(
            f"{len(left)} of {len(names)} pack(s) were not scored and imported; "
            f"they stay in exports/packs. See {scoring.get('log', 'the scorer log')}"
        )


STEPS: tuple[tuple[str, Callable[[Run, RunStore], None]], ...] = (
    ("scraping", step_scrape),
    ("exporting", step_export),
    ("scoring", step_score),
)


def _promote_no_reply(run: Run) -> None:
    """The Applied -> No Reply move runs here and on an explicit API call, never on a read."""
    db = JobDB(resolve_db_path(run.options.get("db")))
    try:
        run.detail["promoted_no_reply"] = len(db.promote_no_reply())
    finally:
        db.close()


def _auto_pass(run: Run) -> None:
    """Pending Review rows nobody triaged for 14 days go to Passed with the auto_passed_at marker."""
    db = JobDB(resolve_db_path(run.options.get("db")))
    try:
        run.detail["auto_passed"] = len(db.auto_pass_stale())
    finally:
        db.close()


def execute(run: Run, store: RunStore) -> Run:
    names = [name for name, _ in STEPS]
    resume_at = run.detail.get("failed_step") or run.state
    first = names.index(resume_at) if resume_at in names else 0
    rl = _log(run)
    run.detail["run_log"] = str(rl.path)
    before = run_log.status_counts(_db(run))
    run.detail.setdefault("status_before", before)
    opts = {k: v for k, v in run.options.items() if k != "db"}
    rl.event("start", f"run {run.run_id} (pid {run.pid}) on {_db(run)}, from step {resume_at or 'start'}",
             database=str(_db(run)), options=opts, status_before=before)
    try:
        with _Heartbeat(run, run.options.get("db")):
            _promote_no_reply(run)
            if run.detail.get("promoted_no_reply"):
                rl.event("status", f"{run.detail['promoted_no_reply']} Applied job(s) moved to No Reply after applied",
                         moved=run.detail["promoted_no_reply"])
            _auto_pass(run)
            if run.detail.get("auto_passed"):
                rl.event("status", f"{run.detail['auto_passed']} Pending Review job(s) auto-passed after 14 days",
                         moved=run.detail["auto_passed"])
            for name, step in STEPS[first:]:
                if name == "scraping" and not run.options.get("categories"):
                    continue
                run.state = name
                store.save(run)
                print(f"[run {run.run_id}] {name}")
                rl.event(STEP_EVENT.get(name, name), f"step {name} started", echo=False)
                step(run, store)
        run.state = "done"
        run.detail.pop("failed_step", None)
        run.detail.pop("interrupted_pid", None)
    except Exception as error:
        run.detail["failed_step"] = run.state
        run.error = str(error) if isinstance(error, StepFailed) else f"{type(error).__name__}: {error}"
        run.state = "failed"
        if not isinstance(error, StepFailed):
            traceback.print_exc()
    run.finished_at = _now()
    after = run_log.status_counts(_db(run))
    run.detail["status_after"] = after
    store.save(run)
    change = run_log.status_change(run.detail.get("status_before") or {}, after)
    rl.event("status", "jobs by status, before and after: " + (", ".join(f"{k} {v:+d}" for k, v in change.items()) or "no change"),
             before=run.detail.get("status_before") or {}, after=after, change=change)
    rl.event("end", f"run {run.state}{': ' + run.error if run.error else ''}", level="error" if run.state == "failed" else "info",
             state=run.state, error=run.error or None)
    health = _check_health(run)
    _log_canary(rl, run)
    rl.event("health", f"health {health}", level={"fail": "error", "warn": "warn"}.get(health or "", "info"), health=health)
    return run


def _log_canary(rl: run_log.RunLog, run: Run) -> None:
    """Put the canary and model check details in the run log: which golden job flipped, and why it is not a fail."""
    try:
        import run_health
        conn = run_health.connect(_db(run))
        try:
            rows = run_health.read_checks(conn, run.run_id)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - a log line must never fail the run
        return
    for r in rows:
        if r["check"] in ("canary", "jev_model") and r["severity"] != "ok":
            rl.event(r["check"], r["detail"], level="error" if r["severity"] == "fail" else "warn",
                     severity=r["severity"], observed=r["observed"])


def _check_health(run: Run) -> str | None:
    """Write the run_checks rows. A check never changes the run state; a crash in a check is itself a fail row."""
    try:
        import run_health
    except ImportError as error:
        print(f"[run {run.run_id}] health checks skipped: {error}")
        return None

    db = resolve_db_path(run.options.get("db"))
    canary_on = (run.options.get("canary", True) and os.environ.get("JOB_CANARY", "1") != "0"
                 and run.state == "done" and not scorer_preflight())
    try:
        health = run_health.evaluate(run, db, canary_on=canary_on)
    except Exception as error:  # noqa: BLE001 - the run already finished; report, do not raise
        traceback.print_exc()
        conn = run_health.connect(db)
        try:
            run_health.save(conn, run.run_id, [run_health.Check(
                "health_error", "fail", f"The health checks did not finish: {type(error).__name__}: {error}")], [], set())
        finally:
            conn.close()
        health = "fail"
    print(f"[run {run.run_id}] health {health}")
    return health


def start(options: dict, resume_id: str | None = None) -> Run:
    _ensure_dirs()
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    store = RunStore(options.get("db"))
    try:
        run = store.claim(options, resume_id)
        if resume_id:
            _save_checks(run, store, outcome=False)
        return execute(run, store)
    finally:
        store.close()


def options_from_args(args) -> dict:
    categories = list(CATEGORIES) if args.categories is None else [c.strip() for c in args.categories.split(",") if c.strip()]
    unknown = [c for c in categories if c not in CATEGORIES]
    if unknown:
        raise SystemExit(f"Unknown card(s) {unknown}. Use: {', '.join(CATEGORIES)}")
    try:
        statuses = parse_statuses(getattr(args, "statuses", None))
    except ValueError as error:
        raise SystemExit(str(error))
    return {
        "categories": categories,
        "limit": args.limit,
        "boards": args.boards,
        "max_queries": args.max_queries,
        "max_jobs": args.max_jobs,
        "parallel": max(1, args.parallel),
        "statuses": statuses,
        "db": args.db,
    }
