---
name: test-isolation
description: Use before running pytest in this repo or adding a test that starts pipeline.py, a scraper, or the API. Prevents tests from writing to the live job database or leaving processes running.
---

# Test isolation

- Run `.venv\Scripts\python.exe -m pytest`. System Python lacks fastapi.
- `tests/conftest.py` removes JOB_DB_PATH for each test. A test that needs it uses `monkeypatch.setenv`.
- A test that starts a child process must pass a temp-dir repo copy and temp database. Never use the live database in `job_hunter\local_only\database`.
- A test that needs a POSIX call (`os.killpg`, `time.tzset`) must skip on Windows. A failed kill leaves processes alive.
- After a full run, list python processes. Only the uvicorn API server (port 8000) must remain.
- Known Windows failures: `time.tzset` (test_jev_calls) and file URI form (test_recover_paths).
- Do not open `.env` or `.env.local`.
