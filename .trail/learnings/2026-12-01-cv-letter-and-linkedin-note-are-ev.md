---
title: "CV, letter and LinkedIn note are written by Claude Code in an apply desk sandbox, queued from the app"
date: 2026-12-01
branch: chore/folder-cleanup
cost: { minutes: 13, tokens: 330584 }
id: l-23aabfa3
scope: repo
status: active
replaces: l-f067ef3e
src: agent
touches:
  - apply_desk.py
  - api.py
  - tests/test_apply_desk.py
  - assets/apply_desk/CLAUDE.md
  - assets/apply_desk/.claude/commands/next.md
  - Launch_apply_desk.bat
  - memory.md
  - job_db.py
  - web/src/domain/status.ts
---

## Decided
- The app only queues. Claude Code writes the CV, cover letter and LinkedIn note inside assets/apply_desk, one job per session (/next, then /clear). No writing page in the UI.
- New status In queue. The generic status routes refuse it; only the Add to queue button sets it. Auto-pass ignores it. Removing a queued row restores the earlier status. A done job goes back to Apply. Applied stays a manual move and then stores file names and hashes.
- Hard fact gate: every fact comes from Master_Resume.json. An override needs a typed reason, saved in result.json. New facts enter the JSON only after the user confirms, with a change_log entry.
- No hiring manager name: recruiter note of 300 characters or fewer with [Name]; never guess a name.

## Tried and ruled out
- The app calling an LLM by API to write the files (old apply_pack). It was deleted.

## Watch out
- LibreOffice is not installed, so the kit cannot convert the CV to PDF yet.
- In the code: apply_desk.py, api.py /api/apply-desk routes, job_db.py leave_queue, assets/apply_desk/CLAUDE.md.
