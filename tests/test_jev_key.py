"""jev_key finds the TypeSafe key without printing it. The tests use fake values only."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import jev_key  # noqa: E402

FAKE = "fake-value-for-tests-only"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in (jev_key.ENV, "JEV_API_KEY", jev_key.KEY_FILE_ENV):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(jev_key, "load_dotenv", lambda *a, **k: False)


def test_key_file_env_points_at_another_checkouts_key_file(tmp_path, monkeypatch, capsys):
    key_file = tmp_path / "owner.ak"
    key_file.write_text(f"TYEPSAFE_JEV_API_KEY={FAKE}\n", encoding="utf-8")
    monkeypatch.setenv(jev_key.KEY_FILE_ENV, str(key_file))
    assert jev_key.load() is True
    assert os.environ[jev_key.ENV] == FAKE
    out = capsys.readouterr()
    assert FAKE not in out.out + out.err


def test_environment_key_wins_over_the_key_file(tmp_path, monkeypatch):
    key_file = tmp_path / "owner.ak"
    key_file.write_text("TYPESAFE_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv(jev_key.KEY_FILE_ENV, str(key_file))
    monkeypatch.setenv(jev_key.ENV, FAKE)
    assert jev_key.load() is True and os.environ[jev_key.ENV] == FAKE


def test_missing_key_file_loads_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv(jev_key.KEY_FILE_ENV, str(tmp_path / "absent.ak"))
    assert jev_key.load() is False and jev_key.ENV not in os.environ
