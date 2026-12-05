# Statecharts

These models show how four parts of the UI move between states. Each model has a rule that must always be true. TLC (the TLA+ model checker) finds the shortest path that breaks a rule. Playwright replays each path against the real UI.

## Charts

| Chart | What it shows | Regenerate (from this folder) |
|---|---|---|
| `triage/Triage-statechart/chart.png` | One row through the W and P hotkeys and Undo (U), with the API going down | `(cd triage && node $S from-spec Triage.tla --fixed TriageFixed.tla --expect-broken UndoAllRestores,FailedUndoKept --png)` |
| `bulk/Bulk-statechart/chart.png` | The bulk bar on a locked row and a free row, and the one-shot Unlock | `(cd bulk && node $S from-spec Bulk.tla --fixed BulkFixed.tla --expect-broken BulkCountTrue,UnlockOneShot --cover --png)` |
| `runs/Runs-statechart/chart.png` | Run all, Score only (no scrape), Resume, the live pill, the run panel, and a run whose process stops | `(cd runs && node $S from-spec Runs.tla --fixed RunsFixed.tla --expect-broken NoStartWhileLive,NoPulseWhenDown,PanelNotStale,NoGhostRun --cover --png)` |
| `history-replay/Replay-statechart/chart.png` | Replay on the JEV history call page: playing, paused, the step timer and a batch that changes | `(cd history-replay && node $S from-spec Replay.tla --fixed ReplayFixed.tla --expect-broken IndexInRange,PausedStays --cover --png)` |

`$S` is the path to the pstack statechart script (see [Regenerate the charts](#regenerate-the-charts)). Each `X-statechart/` folder also has one `bug-N.png` and `bug-N.mmd` for each broken path, `stories.md` and `summary.json`. With `--fixed`, the charts mark each bad state "fixed" or "still wrong" with the fix, so there is no separate output for the fixed model. The job_hunter repository has the system chart (UI, API, pipeline and store) in `docs/statechart/system/` and the job status chart in `docs/statechart/`.

| Folder | What it models | Rules |
|---|---|---|
| `triage/` | Hotkey decisions (W, P) and undo (U) on one row | `UndoAllRestores`, `FailedUndoKept` |
| `bulk/` | The bulk bar on a locked row and a free row, and the one-shot Unlock | `LocksHold`, `BulkCountTrue`, `UnlockOneShot` |
| `runs/` | Start (Run all or Score only), resume, the live pill, the run panel, and the run's process | `NoStartWhileLive`, `NoPulseWhenDown`, `PanelNotStale`, `NoGhostRun` |
| `history-replay/` | Replay on the JEV history call page: idle, playing, paused, the step timer and a batch that changes | `IndexInRange`, `PausedStays` |

Each folder has these files:

- `X.tla`: the model of the code before the fix (commit `350cebd`). For `history-replay/`, `Replay.tla` is a naive first design that never shipped. The model was a design check before the code was written.
- `XFixed.tla`: the model of the code with the fix (commit `6d8decf`).
- `runs/` also models Score only and a run whose process stops (Ctrl+C, a reload, a crash). `Runs.tla` has no reaper (job_hunter `51904a1`). `RunsFixed.tla` has the reaper: `GET /api/runs` and `GET /api/runs/live` mark the run failed (job_hunter `fix/interrupted-runs`).
- `X.cfg`: the constants and the rules (invariants).
- `X.map.mjs`: the labels that the chart shows.
- `X-statechart/`: `chart.mmd`, `chart.png`, one `bug-N.mmd` and `bug-N.png` for each broken rule, `stories.md` (each bug as steps) and `summary.json` (the counts).

## Bugs

| Bug | Rule | Steps | Replay before the fix | Replay with the fix |
|---|---|---|---|---|
| Triage 1 | `FailedUndoKept` | Press W. The response arrives. Press U. The API goes down. The undo fails. | Reproduced: "Nothing to undo." | Not reproduced: "Press U to try again." |
| Triage 2 | `UndoAllRestores` | Press W and P quickly. The responses arrive in the other order. Undo both. | Reproduced: the row ends at Watch, not New. | Not reproduced: the row ends at New. |
| Bulk 1 | `UnlockOneShot` | Turn on Unlock. Press P on a row. Press P again. | Not replayed. Before the change, Unlock stayed on and the second change was unlocked too. | Unit tests in `src/domain/__tests__/domain.test.ts` (`unlockLatch`): the second change sends `unlock: "none"`. |
| Bulk 2 | `BulkCountTrue` | Tick a row. It becomes locked on the server. The grid refetches. Press P. | Reproduced: the bar said "1 selected"; the server kept 1. | Not reproduced: the bar said "1 locked will be kept". |
| Runs 1 | `NoGhostRun` | Click Run all. The start returns. The list refetches. The run's process stops. | Reproduced on job_hunter `51904a1` with `docs/statechart/system/replay.py` (ghost run): the live poll returns none and the run list still says scoring. | Not reproduced: the list says failed, "interrupted: the API or process stopped". `tests/e2e/score_only_shots.py` loads Runs with an orphan run, sees Failed with a `run_outcome` fail check, and Resume finishes it. |
| Runs 2 | `NoStartWhileLive` | Click Run all. The start returns. Click Run all again. | Reproduced (`replay.py runs-1`): responses 202, 409. | Not reproduced: the button stays "Starting…"; one 202. |
| Runs 3 | `NoPulseWhenDown` | Start a run. The API goes down. | Reproduced (`replay.py runs-2`): the pill pulses. | Not reproduced: "last seen scraping · API not reachable", no pulse. |
| Runs 4 | `PanelNotStale` | As Runs 1, then the live poll returns. | Same cause and replay as Runs 1. | Same as Runs 1. |
| Runs 5 | `PanelNotStale` | Click Score only. The start returns. The list refetches. The run fails. The live poll returns first. | Reproduced (`replay.py runs-3`, with Run all): the pill goes; the panel says Scraping. | Not reproduced: the pill goes after the list answers; the panel says Failed. |

| Replay 1 | `IndexInRange` | Press Replay. The batch shrinks (a refetch or a filter). | Design check only: the index points past the batch. | `replay()` clamps on every render (`resize`); an empty batch goes to idle. Unit test "a batch that shrinks pulls the index back, and an empty batch is idle". |
| Replay 2 | `PausedStays` | Press Replay. Press Pause. A timer that was already set fires. | Design check only: the call moves while paused. | `replay()` ignores a tick unless playing. Unit test "ignores a tick after Pause and resumes where it paused"; `tests/e2e/history_shots.py` waits a full step after Pause and sees the same call. |

`LocksHold` holds in both models. `UnlockOneShot` breaks in `Bulk.tla` (Unlock was sticky) and holds in `BulkFixed.tla` (`unlockLatch` spends Unlock on the next change). The server keeps locked rows in every path.

## Regenerate the charts

Install Java 11 or later and Node 20 or later. Use the pstack `statechart` skill script. Run these commands from this folder:

```sh
S=path/to/pstack/skills/statechart/scripts/statechart.mjs
(cd triage && node $S from-spec Triage.tla --fixed TriageFixed.tla --expect-broken UndoAllRestores,FailedUndoKept --png)
(cd bulk && node $S from-spec Bulk.tla --fixed BulkFixed.tla --expect-broken BulkCountTrue,UnlockOneShot --cover --png)
(cd runs && node $S from-spec Runs.tla --fixed RunsFixed.tla --expect-broken NoStartWhileLive,NoPulseWhenDown,PanelNotStale,NoGhostRun --cover --png)
(cd history-replay && node $S from-spec Replay.tla --fixed ReplayFixed.tla --expect-broken IndexInRange,PausedStays --cover --png)
```

The script writes TLC files to `X-statechart/tlc/`. Git ignores that folder.

## Replay the bugs

`replay/replay.py` drives the UI with Playwright. It holds or aborts API requests with `page.route` to make each path happen.

1. Start the API on a demo database. Do not use your real database. The replay changes statuses and starts runs.
2. Start the UI (`npm run dev`).
3. Run the replay:

```sh
REPLAY_UI=http://localhost:5180 REPLAY_API=http://127.0.0.1:8010 python replay/replay.py            # all six
python replay/replay.py triage-1 runs-3                                                              # some
```

The script prints `REPRODUCED` or `not repro'd` for each bug. The runs replays need a run that fails at scoring. The demo has no scorer key, so each run fails there.

## What the models leave out

- A Pending Review row. Since the one-step triage change (Phase 1, 26 Oct 2026) your triage moves (Apply, Watch, Passed, Skip, Applied) pass in one step, like Passed to Applied; New and Interview, and every JEV or import write, stay locked. The Passed row stands for the locked case. The lock does not guard a race: `set_status` is a compare-and-set. Unit tests in `src/domain/__tests__/domain.test.ts` (`lockOutcome`) and `job_hunter/tests/test_api.py` cover it.
- Undo of a bulk move with many rows. The models treat one bulk move as one request.
- Runs that start outside the UI (cron, CLI).
- In `runs/`, the run's process stops at most once, and the reaper's 10-minute heartbeat timeout (`orchestrator.HEARTBEAT_STALE_S`) is one step: the process is alive or gone.
- In `runs/`, `scoreOnly` is the start you clicked last. A refused second start does not change the run on the server. The System chart in job_hunter checks that a Score only run never scrapes.
- Two start requests that reach the server at the same time. `orchestrator.claim` uses `BEGIN IMMEDIATE` and refuses the second.
- The grid refetch after a response. The models merge it into the response step.
- In `triage/`, the API goes down one time and does not come back.
- Run health. The checks run after the run state is saved and never change it. The health a run shows is a function of its state and its checks, with no state of its own: `failed` gives "Run failed", no checks give "Not checked", otherwise the worst check (`runHealthLook` in `src/domain/health.ts`, `run_health.rollup` in job_hunter). It adds no transition to start, resume or the live poll, so the Runs model does not include it. A unit test in `src/domain/__tests__/health.test.ts` tries every state, health value and check list instead. See `docs/OBSERVABILITY.md`.
