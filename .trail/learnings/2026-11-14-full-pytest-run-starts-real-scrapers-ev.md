---
title: Full pytest run starts real scrapers that write to the live job database
date: 2026-11-14
branch: dev001/t16-url-intake
id: l-56401a4a
scope: repo
status: active
src: agent
touches:
  - job_db.py
  - tests/test_url_intake.py
  - url_intake.py
  - pipeline.py
  - job_scraper.py
---

## Decided
Run only the test file you changed (for example tests/test_url_intake.py) until test isolation is fixed. Do not run the full suite on this machine.

## Tried and ruled out
Running the full suite with python -m pytest -q. It gave 20 failed and 349 passed, because tests test_score_only and test_run_all started real processes. Those processes ran pipeline.py run-all and job_scraper.py against the live database, and eight of them stayed alive afterwards.

## Watch out
In the code: tests for score_only and run_all; the live database path is job_hunter/local_only/database/jobs.sqlite.
Stopping the leftover processes was denied by the permission classifier, so they must be stopped by hand. Do not stop the API server (uvicorn on port 8000).
