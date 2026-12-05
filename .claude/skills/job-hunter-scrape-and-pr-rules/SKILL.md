---
name: job-hunter-scrape-and-pr-rules
description: Use when scraping job boards, running tests, or opening PRs for job_hunter. Holds confirmed decisions and known errors so they are not repeated.
---

# Decisions (user confirmed)
- Work in the fresh clone `your clone`, not the old `job_hunter` folder.
- Run Python and tests with `job_hunter/.venv/Scripts/python`. The default `python` has no fastapi and fails at test collection.
- Archived files go in `OLD/`. `OLD/` is in `.gitignore`. Do not commit it.
- JEV v2 rules live in `jev_rules.py` (no `_v2` in the name). PR #49 is open. Production test is the next run.
- Indeed and eFinancialCareers: use the API route (requests), never plain-text page scrape.
- Glassdoor: search runs through Scrapling `StealthyFetcher` (branch `dev001/glassdoor-scrapling`). Scope is Glassdoor only.

# Known errors
- Glassdoor job pages and `/job-listing/api/job-details` return 403 "Security | Glassdoor". Scrapling does not clear it. Descriptions stay empty; `jd_refetch` retries them.
- `scrapling install` can stop before the browser download. Run `.venv/Scripts/patchright install chromium`.
- Tests fail with "Run ... is still scraping (pid N)" while a real run holds the lock. Check the PID first. Do not kill it.
- `tests/test_jev_calls.py` fails on Windows: `time.tzset` is missing.

## Decided by the user, 2026-11-30
- At the end of each iteration: commit, push AND keep the pull request current (open it if none; merge main into the branch when it conflicts). A pushed branch without a PR does not count as sent.
- Generated files (web/src/api/schema.d.ts): resolve conflicts by regenerating from the merged API, not by hand.
