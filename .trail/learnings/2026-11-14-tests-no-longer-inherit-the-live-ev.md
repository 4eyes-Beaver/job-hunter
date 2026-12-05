---
title: "Tests no longer inherit the live database path, so the full suite is safe to run"
date: 2026-11-14
branch: dev001/t16-url-intake
id: l-c22f3643
scope: repo
status: active
replaces: l-56401a4a
src: agent
touches:
  - job_db.py
  - tests/test_interrupted_runs.py
  - tests/test_url_intake.py
  - url_intake.py
  - tests/test_run_all.py
---

## Decided
tests/conftest.py removes JOB_DB_PATH from the environment for every test. The full suite can run again on this machine.

## Tried and ruled out
Blaming the fake scraper. The cause was that importing job_db or api loads JOB_DB_PATH from .env.local into the pytest process, and the run() helper passes that environment to the pipeline in the repo copy.

## Watch out
test_a_killed_run_is_marked_interrupted_and_resume_finishes_it needs os.killpg. Windows has none, so without the skip it left 8 processes alive. It now skips on Windows. Two other tests still fail on Windows (time.tzset, file URI form); they leave no processes.
In the code: tests/conftest.py, tests/test_interrupted_runs.py, tests/test_run_all.py (run helper).
