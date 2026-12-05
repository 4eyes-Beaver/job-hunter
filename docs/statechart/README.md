# Statecharts

| Chart | What it shows | Regenerate |
| --- | --- | --- |
| `chart.png` (this folder) | How one job's status moves through the register: scrape, clicks, Auto-score, imports, reset and No Reply | See [Regenerate the chart](#regenerate-the-chart) below |
| `system/System-statechart/chart.png` | The UI, the API, the pipeline and the store together: Run all, Score only, Resume, locks and Undo, and a run whose process stops | See `system/README.md` |
| `system/components.png` | Repos, ports, env vars and the files each part reads | `node <pstack>/skills/statechart/scripts/statechart.mjs render system/components.mmd --out system/components.png` |

Each chart folder has `chart.mmd`, `chart.png`, one `bug-N.mmd` and `bug-N.png` per broken path, `stories.md` and `summary.json`. The system chart is checked with `--fixed SystemFixed.tla`, so its charts mark each bad state fixed or still wrong. The job status chart has no fixed model; its bugs were fixed in code and are replayed by `replay_bugs.py`. The UI charts (triage, bulk, runs, history replay) are in `web/docs/statechart/`.

# Job status statechart

`chart.png` shows how one job's status moves through the register in `database/jobs.sqlite`. It covers the scrape, your clicks, Auto-score, the Score page dropbox, the Chat score import, `reset-scores`, and the 14-day No Reply promotion. Red boxes break a rule. `stories.md` tells each bug as numbered steps, and `bug-N.png` draws each one.

The chart comes from a TLA+ model, `JobStatus.tla`. The TLC model checker explores every order of the actions in the model and checks three rules:

- **DecisionKept.** A job you marked Passed, Applied, Interview, or Rejected keeps that status until you change it. The one automatic move is Applied to No Reply after 14 days.
- **ReviewKept.** A job you put in Pending Review stays there until you move it.
- **NoReplyOnlyAfterWait.** A job becomes No Reply only when your latest Applied mark is more than 14 days old.

Each action in `JobStatus.tla` has a comment that names the file and line it models.

One change from `356a4d5`: a score-0 import (a JEV reject) now sets `Skip`, not `Passed` (`job_db.SCORER_REJECT_STATUS`). Each status has one meaning: `Skip` = skipped by JEV or by you, `Passed` = your own pass, `Rejected` = the employer rejected you. The stories below end in `Skip` where they used to end in `Passed`.

## Bugs found

All six stories in `stories.md` reproduce against the real code. `replay_bugs.py` replays each story through the FastAPI routes in `api.py`, `pipeline.py` subcommands, the scorer's import function, and the Score page handler in `app.py`.

| Bug | Rule | What happens |
| --- | --- | --- |
| 1 | DecisionKept | A score import that started before you clicked Passed moves the job to Skip (score 0) or Pending Review. |
| 2 | ReviewKept | A score import that started before you clicked Pending Review moves the job to Skip. |
| 3 | DecisionKept | `pipeline.py import --apply-status` overwrites No Reply with Apply or Skip. |
| 4 | DecisionKept | `pipeline.py reset-scores` resets No Reply to New. |
| 5 | NoReplyOnlyAfterWait | A job you mark Applied today becomes No Reply at once if an older Applied stamp exists. Rejected also writes that stamp. |
| 6 | DecisionKept | An old score CSV dropped on the Score page overwrites No Reply with Skip or Pending Review. |

Bugs 1 and 2 happen because the score import skips only the statuses in its `live` set, and that set leaves out Passed and Pending Review (`score_fit_and_anzsco_batch.py:654` at the time of the model, now `jev_scorer.import_fit_csvs`; `app.py:82`). For any other status that differs from the target, the import calls `set_status` with `force=True` (`score_fit_and_anzsco_batch.py:702-704`, `app.py:123-125`), which skips the lock in `job_db.py:180-192`. Auto-score packs only New and Apply jobs (`pipeline.py:95-133`), so the bug needs your click to land after the pack and before the import. Bugs 3, 4, and 6 happen because `PROTECTED_STATUSES` in `job_db.py:98` leaves out No Reply, and the `live` set in `app.py:82` leaves it out too. Bug 5 happens because `set_status` stamps `applied_at` only once (`job_db.py:725`) and Rejected stamps it too (`job_db.py:731`). The note at `app.py:877` says days open count from the first Applied stamp, so bug 5 can be a design choice. Either way, the promotion marks the job No Reply on the day you mark it Applied.

## Replay the bugs

From the repository root, run:

	pip install fastapi httpx pandas streamlit python-dotenv typesafe-sdk
	python docs/statechart/replay_bugs.py

The script copies the repository into a temporary folder, so it never touches your `jobs.sqlite`. It fakes two steps. "14 days pass" moves `applied_at` back 15 days. "The scorer imports" calls `import_fit_csvs`, the function the scorer calls after the LLM step, because the LLM step needs API keys and a prompt file that this repository does not have.

## Regenerate the chart

The chart uses the `statechart` skill from pstack and TLC (`tla2tools.jar`). From this folder, run:

	node <pstack>/skills/statechart/scripts/statechart.mjs from-spec JobStatus.tla --title "Job status in the register" --cover --expect-broken DecisionKept,ReviewKept,NoReplyOnlyAfterWait --png

The script writes to `JobStatus-statechart/`. Copy `chart.*`, `bug-*`, `stories.md`, and `summary.json` back here. `JobStatus.map.mjs` holds the reader-facing labels.

## What the model leaves out

- One job only. Duplicates, soft duplicates, re-seen touches, delete, and dedupe are not modelled.
- Watch is not modelled. Your clicks go to Pending Review, Passed, Applied, Interview, and Rejected.
- Time is a single tick: an Applied stamp is under 14 days old, or over.
- The Chat import is not tied to a pack. It can land on any job at any time.
- `--force` on the command line, **Unlock** in Streamlit, and bulk edits in the React UI are one action, "you unlock and set".
- The scorer's LLM calls, retries, and ANZSCO scores are not modelled. Only the final CSV import is.
