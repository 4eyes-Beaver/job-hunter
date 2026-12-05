"""A run whose process is gone is marked failed (interrupted), shows a run_outcome fail check, and resumes."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
import types
from pathlib import Path

try:
    import typesafe_sdk  # noqa: F401
except ImportError:
    stub = types.ModuleType("typesafe_sdk")
    stub.Choice = stub.Noul = stub.Score = lambda *a, **k: (a, k)
    sys.modules["typesafe_sdk"] = stub

import pytest
from fastapi.testclient import TestClient

import api
import orchestrator
from tests.test_run_all import last_run, repo, run, waiting, archived  # noqa: F401 - repo is a fixture

ORPHAN = "20261025_034916_3bd7"


def dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return proc.pid


def put(path: Path, run_id: str, state: str, pid: int, **detail) -> None:
    store = orchestrator.RunStore(path)
    store.save(orchestrator.Run(run_id=run_id, options={"categories": []}, state=state, pid=pid, detail=detail))
    store.close()


@pytest.fixture
def db(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "jobs.sqlite"
    monkeypatch.setenv("JOB_DB_PATH", str(path))
    monkeypatch.setattr(api, "resolve_db_path", lambda *a: path)
    return path


def test_reading_the_live_run_marks_a_run_with_a_dead_process_failed(db):
    put(db, ORPHAN, "scraping", dead_pid(), heartbeat_s=30)
    client = TestClient(api.app)
    assert client.get("/api/runs/live").json() is None
    r = client.get(f"/api/runs/{ORPHAN}").json()
    assert (r["state"], r["error"], r["failed_step"]) == ("failed", orchestrator.INTERRUPTED, "scraping")
    assert r["health"] == "fail"
    [outcome] = [c for c in client.get(f"/api/runs/{ORPHAN}/checks").json()["checks"] if c["check"] == "run_outcome"]
    assert outcome["severity"] == "fail" and orchestrator.INTERRUPTED in outcome["detail"]
    assert "scraping" in outcome["detail"]


def test_api_startup_marks_the_interrupted_run_failed(db):
    put(db, ORPHAN, "scoring", dead_pid())
    with TestClient(api.app):
        pass
    store = orchestrator.RunStore(db)
    got = store.get(ORPHAN)
    store.close()
    assert (got.state, got.error, got.detail["failed_step"]) == ("failed", orchestrator.INTERRUPTED, "scoring")


def test_a_run_with_a_live_owner_is_left_alone_and_a_stale_heartbeat_is_not(db):
    put(db, ORPHAN, "scraping", os.getpid(), heartbeat_s=30)
    client = TestClient(api.app)
    assert client.get("/api/runs/live").json()["run_id"] == ORPHAN

    store = orchestrator.RunStore(db)
    store.conn.execute("UPDATE pipeline_runs SET updated_at = '2026-10-25T00:00:00+00:00'")
    assert orchestrator.reap_interrupted(store) == [ORPHAN], "same pid, but no beat for 10 minutes: a reused pid"
    store.close()


def test_the_reaper_skips_a_row_that_changed_since_it_was_read(db, monkeypatch):
    put(db, ORPHAN, "scraping", dead_pid())
    store = orchestrator.RunStore(db)
    real = orchestrator.owner_alive

    def resumed_meanwhile(run, now=None):
        other = orchestrator.RunStore(db)
        other.conn.execute("UPDATE pipeline_runs SET pid = ?, updated_at = 'later'", (os.getpid(),))
        other.close()
        return real(run, now)

    monkeypatch.setattr(orchestrator, "owner_alive", resumed_meanwhile)
    assert orchestrator.reap_interrupted(store) == []
    assert store.get(ORPHAN).state == "scraping"
    store.close()


def test_on_windows_liveness_never_sends_a_console_signal(monkeypatch):
    """os.kill(pid, 0) is CTRL_C_EVENT on Windows: it stopped the API and the run on 25 Oct 2026."""
    import ctypes

    class Kernel32:
        def OpenProcess(self, access, inherit, pid):
            return 7

        def GetExitCodeProcess(self, handle, out):
            out._obj.value = 259
            return 1

        def CloseHandle(self, handle):
            return 1

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "windll", types.SimpleNamespace(kernel32=Kernel32()), raising=False)
    monkeypatch.setattr(os, "kill", lambda *a: pytest.fail("os.kill on Windows sends Ctrl+C to the console"))
    assert orchestrator._pid_alive(4242) is True


def test_on_windows_the_run_starts_in_its_own_process_group(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x8000000, raising=False)
    assert api._detached() == {"creationflags": 0x8000200}
    monkeypatch.setattr(sys, "platform", "linux")
    assert api._detached() == {"start_new_session": True}


@pytest.mark.skipif(not hasattr(os, "killpg"), reason="needs os.killpg; without it the run is never killed and its processes stay alive")
def test_a_killed_run_is_marked_interrupted_and_resume_finishes_it(repo: Path):
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    env.update(TYPESAFE_API_KEY="fake-key", FAKE_SCRAPE_HANG="1")
    proc = subprocess.Popen([sys.executable, "pipeline.py", "run-all"], cwd=repo, env=env, start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 30
    while not (repo / "scrape_calls.txt").exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    os.killpg(proc.pid, signal.SIGKILL)
    proc.wait()
    assert last_run(repo)["state"] == "scraping", "a killed process leaves its row behind"

    reap = subprocess.run([sys.executable, "-c", "import orchestrator as o; print(o.reap_interrupted(o.RunStore('database/jobs.sqlite')))"],
                          cwd=repo, capture_output=True, text=True, timeout=60)
    assert reap.returncode == 0, reap.stderr
    r = last_run(repo)
    assert (r["state"], r["error"], r["detail"]["failed_step"]) == ("failed", orchestrator.INTERRUPTED, "scraping")

    done = run(repo, "run-all", "--resume", r["run_id"])
    assert done.returncode == 0, done.stdout + done.stderr
    r2 = last_run(repo)
    assert (r2["run_id"], r2["state"], r2["error"]) == (r["run_id"], "done", "")
    assert waiting(repo) == [] and len(archived(repo)) == 1


def test_resume_clears_the_old_attempts_checks_before_it_runs(db, monkeypatch):
    """Otherwise the Runs page reads the interrupted run_outcome as the resumed run's result."""
    import run_health

    put(db, ORPHAN, "scoring", dead_pid())
    store = orchestrator.RunStore(db)
    assert orchestrator.reap_interrupted(store) == [ORPHAN]
    store.close()
    assert [c["check"] for c in run_health.read_checks(run_health.connect(db), ORPHAN)] == ["run_outcome"]

    seen = {}

    def fake_execute(run, store):
        seen["checks"] = run_health.read_checks(run_health.connect(db), run.run_id)
        return run

    monkeypatch.setattr(orchestrator, "execute", fake_execute)
    orchestrator.start({"db": str(db), "categories": []}, resume_id=ORPHAN)
    assert seen["checks"] == []
