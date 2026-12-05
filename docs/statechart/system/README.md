# System statechart

How the UI (web/), the API (`api.py`), the pipeline (`orchestrator.py`, `jev_scorer.py`) and the store (`job_db.py`) move together. Each condition in `System.tla` cites the file and line it models. The model was built from job_hunter `7aa1eaa` and job-ops-system `a9bb52c`. Score only (no scrape), Resume and the run's process were added from job_hunter `feat/score-only` and job-ops-system `feat/score-only-ui`. `System.tla` has no reaper (job_hunter `51904a1`).

| File | What it is |
|---|---|
| `components.mmd`, `components.png` | Repos, ports, env vars, and which `local_only` files are read. Generate CV is in the backlog (not routed; `BACKLOG.md`) |
| `System-statechart/chart.png` | The overview chart: 200 states, 209 transitions (the shortest path to each settled state plus every bug path) |
| `System-statechart/bug-1.png` to `bug-6.png` | The broken paths: 1, 2, 5 and 6 break NoGhostRun; 3 and 4 break LockNeedsUnlock |
| `System-statechart/stories.md` | The steps of each bug, the replay result, and what the model leaves out |
| `System.tla` | The model of the code as it is |
| `gen_fixed.py` → `SystemFixed.tla` | The same model with the fixes: the two lock fixes (job_hunter #16, job-ops-system #7) and the reaper (job_hunter `fix/interrupted-runs`) |
| `System.cfg` | The seven rules TLC checks |
| `System.map.mjs` | Labels for the chart |
| `replay.py` | Runs the lock bugs and the ghost run against the real code on a temporary database |

## Rules

| Rule | Today |
|---|---|
| NoPassedWhenFailed: the Runs page never shows a pass for a failed run | Holds (`ui health.ts:65`) |
| ArchiveOnlyFullyScored: a pack is archived only after every job is scored and imported | Holds (`jev_scorer.py:716`, `:723-727`; `orchestrator.py:407-418`) |
| UINeverWritesDB: only `JobDB` behind the API writes the database | Holds (the UI only calls `fetch`) |
| LockNeedsUnlock: a locked row changes only with a one-shot Unlock | Broken (bugs 3 and 4): see `stories.md`. Holds in `SystemFixed.tla` |
| ScoreOnlyNeverScrapes: a Score only run never scrapes | Holds (`orchestrator.py:610` skips the scrape step when there are no categories) |
| ScoreOnlyPacksPicked: a Score only run packs only the statuses you picked (New) | Holds (`orchestrator.py:474` packs `options.statuses`) |
| NoGhostRun: after the Runs page polls, it never shows a run as running when its process is gone | Broken in `System.tla` (bugs 1, 2, 5 and 6): `live_run` hides the run, and `GET /api/runs` keeps it live. Holds in `SystemFixed.tla`: the poll and the API start mark the run failed, and Resume continues it |

With the fixes, 410 chart states are fixed and 0 are still wrong.

TLC explored 29972 states and 105768 transitions.

Status meanings (job_hunter `feat/jev-reject-skip`): the scorer import targets Skip (score 0, a JEV reject) or Pending Review (`Targets` in `System.tla`). Passed now comes only from you. Skip is not locked, so the chart has more states than before (188 → 200). In this regen, the TLC run for NoGhostRun stopped on an internal TLC error (`ArrayIndexOutOfBoundsException`, TLC 2.19) after it found the bug. The NoGhostRun paths it printed are complete, but that run did not check every state. The overview chart and the other rules come from complete runs.

## Regenerate

Needs Java 17+ and Node. `statechart.mjs` is the pstack statechart skill script.

```
cd docs/statechart/system
python3 gen_fixed.py
node statechart.mjs from-spec System.tla --fixed SystemFixed.tla --expect-broken LockNeedsUnlock,NoGhostRun --cover --title "Job hunter system" --png
node statechart.mjs render components.mmd --out components.png
python3 replay.py
```

## What the model leaves out

- One run, one job row and one pack. A second run that starts while a ghost run is listed is not modelled (`RunStore.claim` in `orchestrator.py` reaps first).
- The run's process stops once, during scoring. The Runs chart (web/docs/statechart/runs) lets it stop in any step.
- The heartbeat timeout (`orchestrator.HEARTBEAT_STALE_S`, 10 minutes) is one step: the process is alive or gone.
- Score only picks New, the default. The API refuses locked statuses (`orchestrator.parse_statuses`, `tests/test_score_only.py`).
- Run all packs New, Apply and Watch. Before this change, the model packed only New.
