# Instructions for coding agents

## Before you change code

- Read `docs/GLOSSARY.md`. Use the names that it gives.
- job_hunter owns all data and all lock rules. Do not add a second writer to `jobs.sqlite`.
- Do not call JEV and do not scrape boards in tests. Use the demo database.

## When you change code

- Give each new button, link or input a `data-testid` or an `aria-label`. Add the id to `docs/GLOSSARY.md`.
- Do not use `as` casts. ESLint stops them. Parse API data at the boundary in `src/api/`.
- Put pure rules in `src/domain/`. Test them in `src/domain/__tests__/`.
- If you change undo, the bulk bar, start, resume or the live poll, update the related model in `docs/statechart/`. Run the replay in `docs/statechart/replay/`.

## Before you push

Run these commands. All must pass:

```sh
npm run typecheck && npm run lint && npm test && npm run build
```

## Secrets

- Do not read, print or commit API keys. Keys stay in the job_hunter environment.
- `scripts/secret_scan.py` runs in CI and in the pre-commit hook (`pre-commit install`). It prints the path, line and pattern name only. Do not skip it.
