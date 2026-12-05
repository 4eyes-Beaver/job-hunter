# CONTEXT: web

## Working rules
1. At the start of a session, read CONTEXT.md (or the related files). Tell the user which files you read.
2. At the end of each iteration, write back to CONTEXT.md.
3. Keep this file at a maximum of 3000 characters. If it becomes too long, make the earlier text shorter.
4. Write this file in ASD-STE100 Simplified Technical English.
5. For a feature change, take a screenshot and get approval from the user before you push a branch or open a PR.
6. Before you push, run: `npm run typecheck && npm run lint && npm test && npm run build`. All must pass.
7. Obey AGENTS.md and docs/GLOSSARY.md. Give each new control a `data-testid` or `aria-label`. Add it to the glossary.

## Repository
- This repo is the browser UI (React, Vite, TanStack). The API and the data are in 4eyes-Beaver/job-hunter (`api.py`).
- Pure rules are in `src/domain/`. Tests are in `src/domain/__tests__/` and next to the routes.
- Local test: start `uvicorn api:app` in a job_hunter copy with the demo DB. Then start `npx vite` with `JOB_API_URL`.

## History
- PR #18: Ops Deck restyle, System map, Ctrl/Cmd+K palette.
- PR #20/#21: System map run picker and proportional replay.
- PR #22 (merged 26 Oct 2026): the replay takes the picked speed (5, 10 or 20 s, default 10 s) of wall-clock time. Before, reduced motion jumped to the end and a short run played in 3-4 s.

## Iteration: JEV batch flow (branch feat/jev-history-flow, on main, not pushed)
- JEV history has two tabs: Calls (default) and Batch flow (`?tab=flow`).
- Batch flow: one particle per ad decision of the run and kind. Board boxes -> JEV hub -> Accept, Borderline, Rejected (Unknown only if failed calls). The counters end on the batch totals.
- Mapping: `outcomeOf` (domain/history.ts), the same as the Calls tab.
- Shared parts: `components/SpeedPicker.tsx` and `components/useReplayClock.ts`. Model: `domain/jevFlow.ts`.
- Panels: decision stream, totals, score bins, results by board and by lane. The lane comes from `GET /api/jobs/v2` (not on JevCall).
- Demo data is small (14 job calls). A synthetic 3000-call batch is only in tests.
- Measured: 10 s = 10.02 s, 5 s = 5.02 s, 20 s = 20.01 s.
- Status: the user must approve the screenshots before the push and the PR.

## Iteration: URL intake (branch dev001/t16-url-intake, not committed)
- Runs page: "Add jobs by link" panel (`components/UrlIntakeForm.tsx`). Input takes links separated by ";".
- Calls `POST /api/intake` (api.py, `url_intake.py`). Rules in `domain/intake.ts`.
- Typed client regenerated from PowerShell, not Git Bash (`src/api/schema.d.ts`, insertions only). See the learning in `.trail/learnings/`.
- Checks: typecheck, lint, npm test, build all pass.
- Status: screenshot approved. Committed and PR opened.
