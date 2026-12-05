---
title: "CV, cover letter and LinkedIn note are written by Claude Code in a small sandbox folder fed by a queue, not by a page or API in the app"
date: 2026-11-30
branch: chore/folder-cleanup
cost: { minutes: 17, tokens: 359068 }
id: l-726219ec
scope: repo
status: active
src: agent
touches:
  - docs/GAP_ANALYSIS_career-ops.md
  - pytest.ini
  - Launch_job_hunt.bat
---

## Decided
- Production writing happens in Claude Code, started inside one sandbox folder, so it reads only that folder (less noise, fewer tokens).
- The app only gets one button on the job drawer: add this job to a queue (CSV plus the job ad text in a file). No dedicated writing page.
- Lifecycle: queued, grilling (max 5 questions, facts saved to the master JSON only after the user confirms), drafted, done. On done, the job moves to an Old folder inside the sandbox.
- Applied stays a manual action by the user, after they send the application by hand. The app then saves the CV and letter file names and hashes against the job.
- Fact gate stays hard. An override needs a typed reason that is saved.

## Tried and ruled out
- The app calling an LLM by API to write the files (apply_pack). Left in place, hidden from the UI, removal later.
- A "Mark Applied" step that forces a review tick. The user applies by hand.

## Watch out
- The app writes only the queue and inbox. Claude Code writes everything else. Do not let the app write into the output or Old folders.
- Design is still in the grilling stage. Layout and names are proposals until the user confirms.

In the code: sandbox proposed at assets/apply_desk (gitignored); existing kit in assets/claude/Script and Skill; unused API in apply_pack/ and /api/apply-pack.
