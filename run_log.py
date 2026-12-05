"""The durable record of one run: an append-only text log and run_events rows.

    <db folder>/run_logs/run_<run_id>.log   (or JOB_RUN_LOG_DIR; never inside git: see .gitignore)
    run_events table in the same jobs.sqlite as the run

Every step writes one event per thing it did, with its counts, so a finished run always explains itself:
which database it used, what each card found and inserted, what it packed, what JEV scored, what the
import changed, and the jobs by status before and after. Messages never hold a secret: values of
key-like environment variables are replaced before a line is written.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from job_db import repo_path

LOG_DIR_ENV = "JOB_RUN_LOG_DIR"
LEVELS = ("info", "warn", "error")

SCHEMA = """
CREATE TABLE IF NOT EXISTS run_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id      TEXT NOT NULL,
    ts          TEXT NOT NULL,
    step        TEXT NOT NULL,
    level       TEXT NOT NULL CHECK (level IN ('info', 'warn', 'error')),
    message     TEXT NOT NULL,
    counts_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_run_events_run ON run_events (run_id, id);
"""

_KEY_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD|PASSWD)", re.I)
_KEY_ASSIGN = re.compile(r"(?i)\b([A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD)[A-Z0-9_]*)\s*=\s*\S+")


def log_dir(db_path: str | Path) -> Path:
    """JOB_RUN_LOG_DIR (relative to the repo folder), else run_logs next to the database."""
    raw = os.environ.get(LOG_DIR_ENV)
    return repo_path(raw) if raw else Path(db_path).resolve().parent / "run_logs"


def log_path(db_path: str | Path, run_id: str) -> Path:
    return log_dir(db_path) / f"run_{run_id}.log"


def redact(text: str) -> str:
    """Hide the value of every key-like environment variable, and NAME=value pairs whose name looks like a key."""
    for name, value in os.environ.items():
        if value and len(value) >= 8 and _KEY_NAME.search(name):
            text = text.replace(value, "<hidden>")
    return _KEY_ASSIGN.sub(lambda m: f"{m.group(1)}=<hidden>", text)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ensure(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


class RunLog:
    """Write-only. A failure to write is printed and never stops the run."""

    def __init__(self, db_path: str | Path, run_id: str):
        self.db, self.run_id = str(db_path), run_id
        self.path = log_path(db_path, run_id)

    def event(self, step: str, message: str, level: str = "info", echo: bool = True, **counts: Any) -> None:
        assert level in LEVELS, level
        ts = _now()
        message = redact(message)
        body = json.dumps(counts, sort_keys=True, default=str) if counts else "{}"
        body = redact(body)
        line = f"{ts} [{step}] {level.upper()} {message}" + (f" {body}" if counts else "")
        if echo:
            print(line, flush=True)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError as error:
            print(f"[run {self.run_id}] run log not written: {error}")
        try:
            conn = sqlite3.connect(self.db, timeout=30)
            try:
                ensure(conn)
                with conn:
                    conn.execute("INSERT INTO run_events (run_id, ts, step, level, message, counts_json) VALUES (?,?,?,?,?,?)",
                                 (self.run_id, ts, step, level, message, body))
            finally:
                conn.close()
        except sqlite3.Error as error:
            print(f"[run {self.run_id}] run event not stored: {type(error).__name__}: {error}")

    def attach(self, step: str, title: str, path: str | Path, skip_prefix: str = "PROGRESS_JSON ") -> None:
        """Copy a child log (a card's scraper log, the scorer log) into the run log, so one file holds everything."""
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        lines = [redact(t) for t in text.splitlines() if not t.startswith(skip_prefix)]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(f"----- {step}: {title} ({path}) -----\n")
                fh.write("\n".join(lines) + "\n")
                fh.write(f"----- end of {title} -----\n")
        except OSError as error:
            print(f"[run {self.run_id}] run log not written: {error}")


def events(conn: sqlite3.Connection, run_id: str) -> list[dict]:
    try:
        rows = conn.execute("SELECT id, run_id, ts, step, level, message, counts_json FROM run_events "
                            "WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()
    except sqlite3.OperationalError:
        return []
    out = []
    for r in rows:
        try:
            counts = json.loads(r[6] or "{}")
        except json.JSONDecodeError:
            counts = {}
        out.append({"id": r[0], "run_id": r[1], "ts": r[2], "step": r[3], "level": r[4], "message": r[5], "counts": counts})
    return out


def status_counts(db_path: str | Path) -> dict[str, int]:
    conn = sqlite3.connect(str(db_path), timeout=30)
    try:
        return {s: int(n) for s, n in conn.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status ORDER BY status")}
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()


def status_change(before: dict[str, int], after: dict[str, int]) -> dict[str, int]:
    """after - before per status, without the zeros."""
    keys = sorted(set(before) | set(after))
    return {k: after.get(k, 0) - before.get(k, 0) for k in keys if after.get(k, 0) != before.get(k, 0)}
