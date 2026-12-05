---
title: "CV, cover letter and LinkedIn note are written by Claude Code in a small sandbox fed by a queue; the app's own writing pack is deleted"
date: 2026-11-30
branch: chore/folder-cleanup
cost: { minutes: 12, tokens: 33811 }
id: l-f067ef3e
scope: repo
status: active
replaces: l-726219ec
src: agent
touches:
  - api.py
  - web/src/api/queries.ts
  - web/src/api/types.ts
  - web/src/routes/AnalyticsPage.tsx
  - web/src/routes/register/Drawer.tsx
---

## Decided
- Production writing happens in Claude Code, started inside one sandbox folder, so it reads only that folder (less noise, fewer tokens).
- The app only gets one button on the job drawer: add this job to a queue (CSV plus the job ad text in a file). A new job status "In queue" marks it. No writing page.
- Lifecycle: queued, grilling (max 5 questions; facts go to the master JSON only after the user confirms), drafted, done. On done the job moves to an Old folder in the sandbox.
- Applied stays a manual action after the user sends the application by hand. The app then saves the CV and letter file names and hashes against the job.
- Fact gate stays hard. An override needs a typed reason that is saved.
- The apply_pack module, its API routes, the Apply tab and the CV content usage section were deleted on 2026-12-01 (user: delete now if unused).

## Tried and ruled out
- The app calling an LLM by API to write the files.
- A forced "reviewed" tick before Applied. The user applies by hand.

## Watch out
- The app writes only the queue and inbox. Claude Code writes everything else. Never let the app write into the output or Old folders.
- Design is still being grilled. Folder names are proposals until confirmed.

In the code: sandbox proposed at assets/apply_desk (gitignored); old kit in assets/claude/Script and Skill; removed: apply_pack/, /api/apply-pack*, web ApplyPackPanel and BulletUsage.
