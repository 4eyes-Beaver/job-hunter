---
title: "trail check flags apply-desk queue release as a contradiction of link intake; the fix is a rename, not a reword"
date: 2026-12-02
branch: chore/folder-cleanup
cost: { minutes: 6, tokens: 148998 }
id: l-51437383
scope: repo
status: active
src: agent
touches:
  - jev_rules.py
  - jev_scorer.py
  - job_scraper.py
  - run_health.py
  - tests/test_jev_scorer.py
  - tests/test_run_health.py
  - api.py
  - job_db.py
---

## Decided
Left the conflict in place on PR 54. The check matches the name leave_queue against an older intake learning ("a failed score would leave no row"). The code moves apply-desk jobs from In queue to Apply, so it is not the same behaviour.

## Tried and ruled out
Rewording the docstring of _desk_sync. The match moved to the leave_queue call, so the reword did nothing and was reverted.

## Watch out
A real clear is a rename of leave_queue (job_db.py, api.py, tests) to a name without "leave", for example release_queue. Not done yet; needs the user's go-ahead.
In the code: api.py _desk_sync (the db.leave_queue call), job_db.py leave_queue.
