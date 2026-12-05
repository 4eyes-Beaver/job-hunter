---
title: "An auto-passed job is marked, and the marker keeps it out of your own Passed verdicts"
date: 2026-11-29
branch: dev001/glassdoor-scrapling
id: l-d16c99ac
scope: repo
status: active
src: agent
touches:
  - impact.py
  - job_db.py
  - orchestrator.py
---

## Decided
- A Pending Review job nobody triaged for 14 days goes to Passed by the system (user decision, 2026-11-29). The row gets a status_history entry by=system with note "auto, 14 days", and metadata auto_passed_at. Any later move clears auto_passed_at.
- The 14 days count from the last move into Pending Review, else status_changed_at, else first_seen_at.
- The auto-pass runs once per pipeline run, next to the Applied to No Reply move. Never on a read.

## Watch out
- Passed means "the user said no". Any analysis that reads Passed as a verdict must skip rows with auto_passed_at (impact._user_verdict does). Add the same check to new analyses, SQL included.
- migrate_jev_reject_to_skip keeps Passed rows with by=system. Auto-passed rows are kept too, which is the wanted result.

In the code: JobDB.auto_pass_stale, set_status(note=...), orchestrator._auto_pass, impact._user_verdict; tests/test_auto_pass.py.
