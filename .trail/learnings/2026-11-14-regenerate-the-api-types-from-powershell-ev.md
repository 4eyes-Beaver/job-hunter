---
title: "Regenerate the API types from PowerShell on Windows, not Git Bash"
date: 2026-11-14
branch: dev001/t16-url-intake
id: l-23e5c724
scope: repo
status: active
src: agent
touches:
  - api.py
  - web/CONTEXT.md
  - web/docs/GLOSSARY.md
  - web/src/api/queries.ts
  - web/src/api/schema.d.ts
  - web/src/routes/RunsPage.tsx
---

## Decided
Regenerate the typed API client with `npx openapi-typescript` run from PowerShell, against a running API.

## Tried and ruled out
- `npm run gen:api` from Git Bash on Windows. It fails with `spawnSync npx ENOENT`, because the script calls `npx` and Git Bash does not resolve `npx.cmd`.
- `./node_modules/.bin/openapi-typescript`. The package is not a project dependency, so the binary is not installed.

## Watch out
In the code: `web/scripts/gen-api.mjs` (calls `npx`), `web/src/api/schema.d.ts` (generated output).
Start the API first (`uvicorn api:app --port 8000`), then run `npx --yes openapi-typescript "http://127.0.0.1:8000/openapi.json" -o src/api/schema.d.ts` in `web/` from PowerShell. The diff should show insertions only. The check is `git diff --stat -- src/api/schema.d.ts`.
