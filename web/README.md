# Job Ops

Job Ops is the browser UI for [job_hunter](https://github.com/4eyes-Beaver/job-hunter).
Use it to examine scored job ads, to start pipeline runs and to monitor applications.

This repository contains only the UI. The job database, the lock rules, the orchestrator and the JEV scorer are in job_hunter.
`job_hunter/api.py` is the only process that writes to `jobs.sqlite`.

## Screens

| Screen | Use it to |
|---|---|
| Dashboard | See the counts, the last run and the scorer status. Click a count to open the related jobs. |
| Job register | Find, filter and sort jobs. Set a status with a hotkey or with the bulk bar. |
| Runs | Start a run, or score jobs that are already in the DB with **Score only (no scrape)**. Monitor its steps and read its log. Resume a failed or interrupted run. |
| Scoring & eval | Do a check of the scorer. Import fit scores or chat scores. |
| Analytics | See the counts by status, board and lane, and the application tracker. |
| Settings | Set the API address, the theme, the density and the lock option. |

`docs/GLOSSARY.md` gives the name, the location and the endpoint of each control.

Score only: tick the statuses (New by default), set **Max jobs** (0 = all) and read the count line, for example "Will pack 3 of 105 New jobs (capped at 3).". Then select **Score only (no scrape)**. The run uses the same steps, log, checks and archive as Run all, but it skips the scrape. `tests/e2e/score_only_shots.py` makes the screenshots against a scratch API with a fake JEV. The repo does not keep them.

## Requirements

- Node.js 20.19 or later.
- job_hunter with `api.py` at API version 2 or later.

## Install

1. Install the packages:

   ```sh
   npm install
   ```

2. Copy the example environment file:

   ```sh
   cp .env.example .env.local
   ```

3. If the API does not use port 8000, change `JOB_API_URL` in `.env.local`.

## Run with job_hunter

1. In the job_hunter folder, start the API:

   ```sh
   uvicorn api:app --port 8000
   ```

2. In this folder, start the dev server:

   ```sh
   npm run dev
   ```

3. Open http://localhost:5173 in a browser.

The dev server sends each `/api` request to `JOB_API_URL`.
Thus, the browser does not make cross-origin requests in development.

This UI needs the job_hunter API. Without it, every screen except settings and theme shows an error, and Run all is turned off.
The system statechart in job_hunter shows how the UI, the API, the pipeline and the store work together, and which files in `local_only` are read.
It is in [`docs/statechart/system/`](https://github.com/4eyes-Beaver/job-hunter/tree/docs/system-statechart/docs/statechart/system) (4eyes-Beaver/job-hunter#14).

## Environment variables

| Variable | Read by | Default | Function |
|---|---|---|---|
| `JOB_API_URL` | `vite.config.ts` | `http://127.0.0.1:8000` | The API address for the dev proxy and the preview proxy |
| `VITE_API_BASE_URL` | the browser bundle | empty | The API origin. Keep it empty when the dev proxy or the same origin serves `/api`. |

You can also set the API address on the Settings screen. The browser keeps that value.

If you serve the built bundle from a different origin, do these steps:

1. Set `VITE_API_BASE_URL` to the API origin before you build.
2. In the job_hunter environment, set `JOB_API_CORS_ORIGINS` to a comma-separated list of the UI origins.

## Commands

| Command | Result |
|---|---|
| `npm run dev` | Starts the dev server on port 5173 |
| `npm run build` | Does a type check, then builds into `dist/` |
| `npm run typecheck` | Runs `tsc -b` |
| `npm run lint` | Runs ESLint |
| `npm test` | Runs the unit tests, the contrast test and the glossary test |
| `npm run check:glossary` | Runs only the glossary test |
| `npm run gen:api` | Makes the typed API client from the job_hunter OpenAPI schema |

CI runs the type check, the lint, the tests and the build for each pull request.

## Rules that the tests enforce

- Each button, link and input must have a `data-testid` or an `aria-label`. `docs/GLOSSARY.md` must contain that id.
- Each text and background pair must have a contrast ratio of 4.5:1 or more.
- Protected statuses (Applied, Interview, Passed, Rejected) do not change unless Unlock is on.
- Each status has one meaning (Settings → Status meanings). A JEV reject sets **Skip**; your own Skip (S) also sets Skip. **Passed** is only your pass after a manual review. **Rejected** is only the employer's rejection. The drawer history says who wrote each status (`by`).

## Design records

- `docs/statechart/` contains the state models of triage, bulk changes and runs. It also contains a Playwright replay of each bug that the models found.
- `docs/OBSERVABILITY.md` gives the run health checks and the actions to do when a check fails.
