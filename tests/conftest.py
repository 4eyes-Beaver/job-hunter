"""Keep tests away from the live job database.

Importing job_db or api loads JOB_DB_PATH from the checkout's .env.local into os.environ. Tests that start
pipeline.py in a copy of the repo pass os.environ to the child, so the child would write to that live database.
A test that needs JOB_DB_PATH sets it itself with monkeypatch.setenv.
"""
import pytest


@pytest.fixture(autouse=True)
def no_live_database_path(monkeypatch):
    monkeypatch.delenv("JOB_DB_PATH", raising=False)
