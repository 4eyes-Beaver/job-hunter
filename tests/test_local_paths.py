"""A checkout finds its database and key file through JOB_DB_PATH and TYPESAFE_KEY_FILE, from the
environment or from .env.local, with paths relative to the checkout. The tests use fake values only."""
from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

import job_db  # noqa: E402
import jev_key  # noqa: E402
from job_db import JobDB, resolve_db_path  # noqa: E402

FAKE = "fake-value-for-tests-only"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in (job_db.DB_PATH_ENV, jev_key.ENV, "JEV_API_KEY", jev_key.KEY_FILE_ENV):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)


def test_job_db_path_is_relative_to_the_checkout_not_the_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("JOB_DB_PATH", "../local_only/database/jobs.sqlite")
    assert resolve_db_path() == job_db.REPO_ROOT / "../local_only/database/jobs.sqlite"
    assert resolve_db_path("explicit.sqlite") == Path("explicit.sqlite")


def test_env_local_sets_the_database_and_a_set_variable_wins(tmp_path, monkeypatch):
    monkeypatch.setattr(job_db, "REPO_ROOT", tmp_path)
    (tmp_path / ".env.local").write_text("JOB_DB_PATH=from_env_local.sqlite\n", encoding="utf-8")
    job_db.load_local_env()
    assert resolve_db_path() == tmp_path / "from_env_local.sqlite"
    monkeypatch.setenv("JOB_DB_PATH", str(tmp_path / "set.sqlite"))
    job_db.load_local_env()
    assert resolve_db_path() == tmp_path / "set.sqlite"


def test_the_api_reads_the_database_that_job_db_path_names(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import api

    chosen = tmp_path / "local_only" / "jobs.sqlite"
    chosen.parent.mkdir()
    with JobDB(chosen) as db:
        db.ingest({"source": "seek", "link": "https://www.seek.com.au/job/81111111", "title": "Process Analyst",
                   "company": "Co", "description": "duties " * 40})
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("JOB_DB_PATH", str(chosen))
    got = TestClient(api.app).get("/api/jobs").json()
    items = got["items"] if isinstance(got, dict) else got
    assert [r["ref_id"] for r in items] == ["81111111"]
    assert not (tmp_path / "database").exists()


def test_a_key_file_that_holds_only_the_key_loads(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(jev_key, "load_dotenv", lambda *a, **k: False)
    key_file = tmp_path / "typesafe_key"
    key_file.write_text(f"{FAKE}\n", encoding="utf-8")
    monkeypatch.setenv(jev_key.KEY_FILE_ENV, str(key_file))
    assert jev_key.load() is True and os.environ[jev_key.ENV] == FAKE
    out = capsys.readouterr()
    assert FAKE not in out.out + out.err


def test_a_relative_key_file_is_relative_to_the_checkout(tmp_path, monkeypatch):
    monkeypatch.setattr(jev_key, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setattr(jev_key, "ROOT", tmp_path / "github_safe")
    (tmp_path / "github_safe").mkdir()
    (tmp_path / "local_only" / "secrets").mkdir(parents=True)
    (tmp_path / "local_only" / "secrets" / "typesafe_key").write_text(f"TYPESAFE_API_KEY={FAKE}\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(jev_key.KEY_FILE_ENV, "../local_only/secrets/typesafe_key")
    assert jev_key.load() is True and os.environ[jev_key.ENV] == FAKE


def test_a_file_with_other_text_is_not_taken_as_a_key(tmp_path, monkeypatch):
    monkeypatch.setattr(jev_key, "load_dotenv", lambda *a, **k: False)
    key_file = tmp_path / "notes"
    key_file.write_text("not a key file\nsecond line\n", encoding="utf-8")
    monkeypatch.setenv(jev_key.KEY_FILE_ENV, str(key_file))
    assert jev_key.load() is False
