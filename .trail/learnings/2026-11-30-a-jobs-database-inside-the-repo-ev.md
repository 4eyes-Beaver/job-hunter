---
title: A jobs database inside the repo folder makes the register check warn about a stray database
date: 2026-11-30
branch: dev001/glassdoor-scrapling
id: l-871759b9
scope: repo
status: active
src: agent
touches:
  - run_health.py
  - web/src/domain/dashboard.ts
---

## Decided
- The one production database is job_hunter/local_only/database/jobs.sqlite. A second jobs.sqlite inside the working clone shows in the UI as "2 database problems" (stray database plus missing descriptions). Move it out, do not delete.
- Pushes come from the fresh clone only. Tell the user at once that the branch is already on GitHub when they ask whether it was sent.
## Watch out
- Running scrapers or API tests from the clone can recreate database/jobs.sqlite. Check run_health.integrity after such runs.
In the code: run_health.py stray_database check; web/src/domain/dashboard.ts unblock-db.
