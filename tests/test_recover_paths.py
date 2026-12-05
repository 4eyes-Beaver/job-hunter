"""recover-scores --from-db as typed on Windows: relative paths, spaces and #, and no SQLITE_USE_URI.

The first version passed on Linux only because Debian's SQLite is built with SQLITE_USE_URI, so a
plain connection read "file:...?mode=ro" in ATTACH as a URI. Windows CPython's SQLite is not, and
the dry run died with "unable to open database: file:database/jobs.sqlite?mode=ro".
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

import recover_scores
from job_db import JobDB, sqlite_uri

REPO = Path(__file__).resolve().parents[1]


def _job(ref: int) -> dict:
    return {"source": "seek", "link": f"https://www.seek.com.au/job/{ref}", "title": f"role {ref}",
            "company": f"Co {ref}", "description": f"duties {ref} " * 30, "keyword": "k", "lane": "l"}


def _make(path: Path, refs) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with JobDB(path) as db:
        for r in refs:
            db.register(_job(r))
    return path


def _count(path: Path) -> int:
    with sqlite3.connect(path) as c:
        return c.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]


def test_windows_paths_become_file_uris_sqlite_accepts():
    assert sqlite_uri(r"D:\example\job_hunter\github_safe\database\jobs.sqlite", read_only=True) == \
        "file:///D:/example/job_hunter/github_safe/database/jobs.sqlite?mode=ro"
    assert sqlite_uri(r"E:\Job Hunt\copy #2 100%\jobs.sqlite_COPY before") == \
        "file:///E:/Job%20Hunt/copy%20%232%20100%25/jobs.sqlite_COPY%20before"
    assert sqlite_uri("e:/x/y.sqlite") == "file:///e:/x/y.sqlite"


def test_relative_paths_resolve_from_the_current_directory(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    posix = (tmp_path / "database" / "jobs.sqlite").as_posix()
    assert sqlite_uri(Path("database") / "jobs.sqlite") == "file://" + ("" if posix.startswith("/") else "/") + posix


def _windows_sqlite(monkeypatch):
    """Make every plain connection behave like Windows CPython's: ATTACH 'file:...' is not a URI there."""
    real = sqlite3.connect

    def connect(*args, **kwargs):
        conn = real(*args, **kwargs)
        if not kwargs.get("uri"):
            def deny_uri_attach(action, arg1, *_):
                if action == sqlite3.SQLITE_ATTACH and (arg1 or "").startswith("file:"):
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK
            conn.set_authorizer(deny_uri_attach)
        return conn
    monkeypatch.setattr(sqlite3, "connect", connect)


def test_recover_reads_a_relative_from_db_without_sqlite_use_uri(tmp_path: Path, monkeypatch):
    target = _make(tmp_path / "local only #1" / "jobs.sqlite", [1, 2])
    repo = tmp_path / "github_safe"
    _make(repo / "database" / "jobs.sqlite", [1, 2, 3, 4, 5])
    monkeypatch.chdir(repo)
    _windows_sqlite(monkeypatch)
    dry = recover_scores.recover(target, "20990101_000000_none", Path("database") / "jobs.sqlite", apply=False)
    assert dry["added"]["jobs"] == 3 and _count(target) == 2, "the dry run counts the 3 stray jobs and writes nothing"
    real = recover_scores.recover(target, "20990101_000000_none", Path(r"database/jobs.sqlite"), apply=True)
    assert real["added"]["jobs"] == 3 and _count(target) == 5
    again = recover_scores.recover(target, "20990101_000000_none", Path("database/jobs.sqlite"), apply=True)
    assert again["added"]["jobs"] == 0 and _count(target) == 5, "safe to repeat"


def _cli(cwd: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    full = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    full.update(env)
    return subprocess.run([sys.executable, str(REPO / "pipeline.py"), *args], cwd=cwd, env=full,
                          capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("relative", [True, False])
def test_the_cli_dry_run_then_apply_with_the_users_paths(tmp_path: Path, relative: bool):
    target = _make(tmp_path / "local_only" / "database" / "jobs.sqlite", [1, 2])
    repo = tmp_path / "Job Hunt" / "github_safe #1"
    stray = _make(repo / "database" / "jobs.sqlite", [1, 2, 3])
    src = str(Path("database") / "jobs.sqlite") if relative else str(stray)
    args = ("recover-scores", "--run", "20990101_000000_none", "--from-db", src)
    dry = _cli(repo, *args, JOB_DB_PATH=str(target))
    assert dry.returncode == 0, dry.stdout + dry.stderr
    assert "DRY RUN" in dry.stdout and "jobs 1" in dry.stdout and _count(target) == 2
    real = _cli(repo, *args, "--apply", JOB_DB_PATH=str(target))
    assert real.returncode == 0, real.stdout + real.stderr
    assert _count(target) == 3 and _count(stray) == 3, "the source is only read"


def test_clear_errors_for_a_missing_from_db_and_for_the_target_itself(tmp_path: Path):
    target = _make(tmp_path / "db dir" / "jobs.sqlite", [1])
    missing = _cli(tmp_path, "recover-scores", "--run", "r", "--from-db", "nope/jobs.sqlite", JOB_DB_PATH=str(target))
    assert missing.returncode != 0 and "no file at" in missing.stderr and str(tmp_path / "nope") in missing.stderr
    same = _cli(tmp_path / "db dir", "recover-scores", "--run", "r", "--from-db", "jobs.sqlite", JOB_DB_PATH=str(target))
    assert same.returncode != 0 and "is the database being repaired" in same.stderr
