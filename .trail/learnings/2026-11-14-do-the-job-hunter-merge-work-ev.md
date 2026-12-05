---
title: "Do the job_hunter merge work in a fresh clone, never from the old local copies"
date: 2026-11-14
branch: main
cost: { minutes: 2, tokens: 15741 }
id: l-4329b56d
scope: repo
status: active
src: agent
touches:
  - pm/TASKS.md
  - pm/DECISIONS.md
---

## Decided
Remaining merge work (pm/TASKS.md T3-T5, T7-T9) is done in a fresh clone of job_hunter, on branches. the owner chose to rename the old folder and clone fresh. the owner chose "subfolder, keep history" for job-ops-system, but GitHub already holds it as web/ (T012).

## Tried and ruled out
Merging job-ops-system into the local github_safe copy: its main is 79 commits ahead and 150 behind origin/main, because origin history was rewritten with git filter-repo.

## Watch out
Pushing from the old local copies would bring back out.csv and docs/screenshots/ that were purged from history. Check `git rev-list --count main..origin/main` before any push.

In the code: pm/DECISIONS.md, pm/TASKS.md on origin/main; local copies in job_hunter/github_safe and job_hunter/job-ops-system.
