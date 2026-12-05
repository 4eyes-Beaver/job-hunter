---
title: "Old project folders are archived, not deleted, and one folder holds all work"
date: 2026-11-30
branch: main
id: l-43a76f01
scope: repo
status: active
src: agent
---

## Decided
- Old or stale copies of the project move to a dated archive folder. Nothing is deleted without the user's say.
- The live clone is renamed to the plain project name. One folder holds code, database, assets and trail.
- Do not touch the career-ops reference folder. Use it only for a read-only gap analysis.

## Tried and ruled out
- Delete the old folders: the user chose archive for safety.
- Keep the clone name with a suffix: the user wants one clear name.

## Watch out
- A running scrape holds the database and starts child jobs from the old path. Check for running python processes before any move or rename.
- The shell session that sits inside a folder locks it, so a folder rename fails. Move the contents instead.
- The Python venv stores absolute paths and must be rebuilt after a move.

In the code:
- Archive: Job_Hunt/_archive/2026-11-30/
- Database path comes from env JOB_DB_PATH (local_only/database/jobs.sqlite). Keep the folder name local_only.
