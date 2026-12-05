# Run health in the UI

The checks run in job_hunter. Their reasons, limits and actions are in
`job_hunter/docs/OBSERVABILITY.md`. This file tells you where the UI shows them.

| Where | What you see | Source |
|---|---|---|
| Sidebar footer | "Last run: checks passed", "warnings" or "checks failed", with a green, amber or red dot. Select it to open Runs. | `GET /api/health/checks` |
| Runs, run panel, Health | The checks of the run in plain words, with the limit and what to do. Only problems show until you select "Show all". | `GET /api/runs/{run_id}/checks` |
| Runs, History | A Health column for each run. "Not checked" means the run is older than the checks or is still live. | `GET /api/runs` |
| Register, JEV column | A "▲ Review" badge on a job that the last run flagged. | `flags` on `GET /api/jobs/v2` |
| Register, drawer | The flag and its detail above the verdict. | `flags` on `GET /api/job` |

The words for each check are in `src/domain/health.ts`. A check that the UI
does not know shows by its id, so a new backend check is never hidden.

To test the UI with demo data:

1. In a demo copy of job_hunter, run `python scripts/demo_seed_health.py --demo-db`.
2. Start the API and `npm run dev`.
3. Run `python tests/e2e/health_shots.py`.

The test checks a healthy run, a run with warnings, a failed canary (red) and
a review badge. It writes screenshots 17 to 20.
