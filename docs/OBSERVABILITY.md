# Run health and scoring alerts

This document tells you what the run health checks do, why they exist, their
limits, and what to do when one fails.

JEV gives almost no signal when it scores badly. These checks give that signal.

## How it works

1. `orchestrator.py` finishes a run and saves its state.
2. `orchestrator.py` then calls `run_health.evaluate()`.
3. `run_health.py` writes one row per check to the `run_checks` table.
4. `run_health.py` writes one row per flagged job to the `job_flags` table.
5. The API gives the rows to the UI:
   - `GET /api/health/checks` gives the newest finished (`done` or `failed`) run.
   - `GET /api/runs/{run_id}/checks` gives one run.
   - `GET /api/runs` gives `health`, `checks_warn` and `checks_fail` for each run.
   - Job rows have a `flags` list.
6. The UI shows a dot in the sidebar, a Health section on the Runs screen, and a
   "Check scoring" badge on flagged jobs (not the match tier "Review").

A check never changes the run state. A run can be `done` and have a failed
check. A `failed` run keeps its Resume button.

Each check has a severity:

| Severity | Meaning | UI |
|---|---|---|
| `ok` | The check passed. | Green dot, "Checks passed" |
| `warn` | Look at it soon. The run data is probably usable. | Amber dot, "Warnings" |
| `fail` | Do not trust the run data until you check it. | Red dot, "Checks failed" |

If a check raises an error, the run gets one `health_error` row with severity `fail`.

The health of a run comes from `run_health.rollup(severities, state)`. The run's
own state comes first:

| Run | Health | UI |
|---|---|---|
| `failed` | `fail`, whatever the checks say | Red cross, "Run failed" |
| finished, no checks | `null` | Grey dot, "Not checked" |
| finished, with checks | the worst check | as in the table above |

Every run gets a `run_outcome` check: `fail` with the failed step and the error,
or `ok`. A failed run checked before `run_outcome` existed has no row; the API
adds it when it reads the run, so the run counts one failed check.

## Limits

The defaults are in `run_health.DEFAULTS`. To change a limit, write a JSON file
with the keys to change. Put it at `health_thresholds.json` in the repository
root, or set `JOB_HEALTH_THRESHOLDS` to its path.

Example:

```json
{"accept_rate_warn": 0.08, "accept_rate_fail": 0.2}
```

## The checks

### 0. Run outcome

| Check | Why | Limit | What to do |
|---|---|---|---|
| `run_outcome` | The other checks only read what the run produced. A run that stopped early can have only `ok` checks. | `fail`: the run state is `failed`. A run whose process is gone gets this check with `interrupted: the API or process stopped` when the API starts or reads `/api/runs` or `/api/runs/live`. | Read the error and the failed step on the Runs screen. Fix the cause, then Resume. An interrupted run needs no fix: Resume it. |
| `pack_scope` | A score-only run packs only the statuses you pick, so the counts in the other checks need that context. | Always `ok`. `observed` is the statuses (for example `New`), `value` the jobs packed, `threshold` the max jobs cap. | Display only. |

### 1. Input completeness

| Check | Why | Limit | What to do |
|---|---|---|---|
| `input_boards` | A board can exit 0 and give no cards. Seek gave 0 cards and Glassdoor gave 403 before. | `warn`: one board gave 0 cards or a block. `fail`: no board gave cards. | Open the card log. Find the board. Check if the board blocks the scraper or changed its page. |
| `input_descriptions` | JEV does not score an ad with almost no text. The job stays unknown. | Under 200 characters. `warn` above 10% of packed ads. `fail` above 30%. | Check the scraper for that board. Score the jobs again after you fix it. |
| `input_truncated` | A cut ad can hide the duties that decide the score. | `fail`: a packed ad is shorter than the same ad in the database. `warn`: 3 or more ads, and over 20%, stop at one length of 1000 characters or more. | For `fail`, check `export_score_pack.py`. For `warn`, find the cap. Ads that an old pack writer cut to 1800 characters before they reached the database carry the `description_cut` flag. They do not count towards `warn`; the check stays `ok` and names them. Run `python pipeline.py flag-cut-descriptions` to flag them, then the next scrape (or `python pipeline.py refetch-descriptions` for LinkedIn) stores the full text. |

### 2. Process trace

| Check | Why | Limit | What to do |
|---|---|---|---|
| `trace_scored` | Each packed job must get a score. | `fail` when scored is less than packed. | Resume the run. If it fails again, read the scoring log. |
| `trace_archive` | A pack goes to `OLD` only when all its rows have a score. Else the missing rows are never scored. | `fail` for each archived pack that is not fully scored. The detail gives the count. | Move the pack back from `OLD`. Resume the run. |
| `trace_imported` | Each scored row must reach the database. | `fail` for bad rows or when the database holds fewer rows than were imported. `warn` for missing rows. | Run `import_scores.py` for the pack. Read its output. |
| `one_database` | Every card and every import must use the run's database. A scraper that ignored `JOB_DB_PATH` once put 1221 new jobs in a stray repo file, so the run packed and scored older rows instead. | `fail` when a card log's `Database:` line or a pack's `imported_db` names another file. | Move the rows over (`recover-scores --from-db`) and remove the stray file. |
| `scores_in_register` | Scores made must be in `jobs`. | `fail` when a job with a JEV call in this run (not canary, no error) has no `jev_decision` and is not locked. | `python pipeline.py recover-scores --run <id>` (dry run), then add `--apply`. No JEV calls. |
| `jev_errors` | Error types need different actions. | `fail` for any auth error (401, 403). `warn` for rate limit (429), timeout, schema or other errors. | Auth: replace the key. Rate limit or timeout: resume later. Schema: JEV changed its answer format; update `jev_scorer.py`. |

### 3. Scoring drift

| Check | Why | Limit | What to do |
|---|---|---|---|
| `drift_accept_rate` | The eval accepts about 1% of 842 jobs. A large change often means JEV or the inputs changed. | `warn` above 5%. `fail` above 15%. | Open the accepted jobs. Check some by hand. Compare with the canary. |
| `drift_unknown` | Unknown jobs are not triaged. | `warn` above 10%. `fail` above 30%. | Read `jev_errors` and `input_descriptions`. Resume or score again. |
| `drift_fit` | A shift in fit scores changes the register order. | `warn` when the median moves more than 15 points from the median of the last 5 runs. The detail gives the H, M and L counts. | Compare a few jobs with an earlier run. |
| `review_near_threshold` | A deciding answer near 0.55 can flip on a small change. | A job is flagged when a deciding probability is within ±0.07 of 0.55 and a move across 0.55 changes the decision. `warn` above 25% of decided jobs. | Look for the "Check scoring" badge in the register. Decide these jobs yourself. |
| `review_fs_disagree` | The banks roster and JEV disagree on financial services. | `warn` for each job where the roster says yes and JEV p is 0.35 or less. | Check the employer. Fix the roster if it is wrong. |
| `review_contradiction` | The stored decision must agree with the rule. | `fail` when the rule gives another decision, when an accept has a family that is not allowed, when an accept has ANZSCO score 0, or when a reject has a score above 0. | Review the job by hand. Look for a change in `jev_rubric.py` or `jev_scorer.decide()`. |

### 4. Stability canary

| Check | Why | Limit | What to do |
|---|---|---|---|
| `canary` | JEV can change without notice, and so can our own rules. The canary scores the same golden jobs each run and compares them with a baseline. | `fail` for a changed decision (or a probability that moves more than 0.10) when the rules are the same, or when the model changed. `warn` when the rules or prompts changed since the baseline, when the baseline has no fingerprint (rules unknown), when a golden call fails, or when the canary did not run. | `fail`: do not trust the run's decisions. Score the golden jobs by hand. `warn` with changed rules: read the flips; if they are what you meant, record a new baseline (below). |
| `jev_model` | A new model can change scores. | `warn` when the model differs from the last run. | Look at `canary` and `drift_*` for the next runs. |

The hard skip filters (`jev_filters.py`) do not run in the canary (`score_pack(..., filters=False)`) and are not in the rules fingerprint. The canary measures JEV only. Merging or changing the filters needs no rebaseline.

The golden jobs are in `eval/jev/canary.json`: 2 Y, 2 B and 2 N labels from
`eval/jev/labels.json`. The first canary run records the baseline in
`database/canary_baseline.json`. A run never overwrites it.

Each baseline entry holds the decision, the answers, the model and a rules
fingerprint (`jev_scorer.rules_fingerprint()`): one hash of the decision rules
(`NOUL_YES`, `MIN_CORE`, the family and disqualifier gates) and one of the
prompts (profile, questions, criteria). The check detail says what changed:

| Detail | Meaning |
|---|---|
| `JEV behaviour changed on the golden jobs: ...` (`fail`) | Same rules and prompts, but a decision flipped or an answer moved. Add `model A -> B` when the model name changed: the model is the likely cause. |
| `rules changed since baseline (rules, prompts); N flips: ...` (`warn`) | The flips follow a change in our own rules or prompts. Each flip reads `ref old -> new (title, company)`. |
| `rules unknown (the baseline has no rules fingerprint); N flips: ...` (`warn`) | The baseline came from before the fingerprint. Rebaseline once. |

The run log (`run_logs/run_<id>.log`) has a `[canary]` line with the same detail
for a `warn` or `fail`, so a flipped job is named in the log too.

To accept the new behaviour, record a new baseline. This scores the golden jobs
now (about 12 JEV calls) and keeps the old file as `canary_baseline.json.bak`:

```sh
python run_health.py --rebaseline-canary          # add --db PATH for another database
```

Deleting `database/canary_baseline.json` also works: the next run records one.

The model is `jev-latest`, a moving name. The baseline keeps the model that answered,
so the canary reports a model change. Pinning a version is a follow-up.

The canary costs about 12 JEV calls per run (6 jobs, 2 calls each). To stop it,
set `JOB_CANARY=0`. The canary runs only when the run is `done` and the scorer
can start.

### 5. Cost and latency

These checks are for display. They give `warn` at most.

| Check | Why | Limit | What to do |
|---|---|---|---|
| `latency_p95` | Slow answers make runs longer. | `warn` when p95 is more than 2 times the median p95 of recent runs. | Nothing is wrong with the scores. Run later if JEV is slow. |
| `tokens_per_job` | Long ads or a new prompt cost more. | `warn` when the mean is more than 2 times the recent median. | Check the ad length and the prompt. |

### 6. Secrets hygiene

`scripts/secret_scan.py` looks for Google (`AIza`), NVIDIA (`nvapi-`) and
`sk-` style keys, and for key files such as `.ak` and `.env`. It prints only the
path, the line number and the pattern name. It never prints the key. It never
opens a key file.

- CI runs it in `.github/workflows/secret-scan.yml`.
- The pre-commit hook runs it. To install the hook, run `pip install pre-commit && pre-commit install`.
- `.gitignore` has `.ak`.

The repository tracks `.ak` now. CI fails until you remove it from git and
replace the key:

```sh
git rm --cached .ak
git commit -m "chore: stop tracking .ak"
```

Then replace the key with the provider. The old key is in the git history.

### 7. Database integrity (`GET /api/integrity`, shown on the dashboard)

These checks read the database the app uses now, not one run.

| Check | Limit | What to do |
|---|---|---|
| `stray_database` | `warn` when `database/jobs.sqlite` or `data/jobs.sqlite` exists in the repo and is not the database in use. | After recovery, move it out of the repo folder. |
| `run_history_missing` | `fail` when `exports/packs/STATS` holds scored packs of a run that `pipeline_runs` does not know. The database was replaced after the run. | `recover-scores --run <id> --from-db <old jobs.sqlite>`. |
| `scores_in_register` | As above, for the newest finished run. | As above. |
| `jd_missing` | `warn` while any ad has under 200 characters of description. The detail gives the count by board, how many are still tried and how many gave up. `GET /api/jd-missing` gives the same counts. | See "Ads with no description". |

## Ads with no description

An ad with under 200 characters of description (`job_db.MIN_JD_CHARS`, the same floor JEV uses) is "missing a
description". JEV marks it `unknown`, so a person has to read it.

Cause (24-26 Oct 2026 data, 22 of 149-183 LinkedIn ads, none on other boards): LinkedIn's public guest endpoint
answers HTTP 429 to a fast run of detail requests. The old scraper returned an empty text on any non-200 answer,
saved the ad, and added its id to the "seen" list. No later scrape asked for that ad again.

What happens now:

1. The scrape asks again on a 429, 5xx or timeout (4 s, 8 s; `Retry-After` wins). After 3 blocked answers in a row
   it stops fetching texts for that card. Each ad saved without text gets a `jd_fetch` row with the error.
2. `run-all` calls `jd_refetch.run()` after the scrape cards, and `pipeline.py scrape` runs it after the scrape. It
   covers ads from earlier runs. To run only this: `python job_scraper.py --refetch-missing-jd`.
3. Each ad has at most 5 attempts (`job_db.MAX_JD_ATTEMPTS`). The wait between two attempts on one ad doubles from 30 minutes.
   A board that blocks 3 times in a row is left for the next session; those attempts count.
   After 5 attempts, or when the board says the ad is gone (404/410), the state is `gave_up`.
   `--retry-gave-up` puts them back to `pending`.
4. Indeed, eFinancialCareers and Glassdoor have no detail fetcher in the re-fetch. Their ads give up at once
   (`no_fetcher:<board>`) so scoring does not wait for them.
5. The pack leaves out an ad that has no description and is still `pending`; the pack event says how many (held back).
   A `gave_up` ad is packed and JEV marks it `unknown`. When the re-fetch stores the text, the ad is packed in the next run.
6. The run log has one line with how many were tried, got their text, failed (and why), gave up, and are still missing.

`jd_fetch(base_url, ref_id, attempts, last_attempt_at, last_error, state)` is created when `JobDB` opens a database. It needs
no backfill: the missing ads come from `jobs`. `python migrate_add_jd_fetch.py` shows the counts first (dry run).

## Run log

Each run writes `run_logs/run_<id>.log` next to the database (or in `JOB_RUN_LOG_DIR`) and one `run_events` row
per step: start (database, options, jobs by status), each card and query (found, inserted, duplicates), the pack
(rows by status, first seen in this run), each scored pack (decisions, errors), each import (updated, same,
unscored, locked, missing, bad, target database), jobs by status before and after, end and health. The card and
scorer logs are copied into the run log. Values of key-like environment variables are replaced by `<hidden>`.
API: `GET /api/runs/{id}/events`, `GET /api/runs/{id}/log/full?download=true`. A run from before run logs gets a
full log built from the child logs it recorded.

## Not done, and why

| Item | Why not |
|---|---|
| RBAC | One person uses the tool. There are no roles. |
| JWT | The API runs on the local machine for one person. Add auth before you expose it on a network. |
| Prompt-injection guards | JEV answers fixed questions with probabilities. The answers do not run tools or change data. A bad ad can give a wrong score; the canary, drift and contradiction checks find that. |
| RAG metrics | The pipeline has no retrieval step. |

## Test the checks

```sh
python -m pytest tests/test_run_health.py tests/test_run_all.py
```

`tests/test_run_health.py` has one or more behaviour tests per check.
`tests/test_run_all.py` runs the orchestrator with a fake JEV. One test flips
the canary and asserts a `fail` row while the run stays `done`.

To see the checks in the UI with demo data, run
`python scripts/demo_seed_health.py --demo-db` on a demo copy. It writes a
healthy run, a run with warnings and a run with a failed canary. It does not
scrape and does not call JEV.

## Match tier is not a health check

The register also shows a match tier (Top match, Highlight, Review, Below) from the two scores. See `match_tier.py`. The tier is a ranking aid. The "Check scoring" badge is a health flag. They are separate, and they have different names.

## JEV call history (`jev_calls`)

Before this table, the only per-job record of a JEV call was the pack stats file
(`exports/packs/STATS/*.json`): one merged entry per job, without the run id, the per-call
split, the choice distributions or the failed attempts. The metadata on each job keeps only
the latest answers.

`jev_scorer.py` now writes one row per JEV call to the `jev_calls` table in the jobs database.
A failed attempt is a row too, and a retry is a new row. Canary calls have `call_kind` `canary`.
A dry run writes nothing. The columns are described in `jev_calls.py`. The table holds no key,
no ad text and no profile text: `request_hash` identifies the request.

Runs scored before the table existed can be rebuilt from their stats files with
`python jev_calls_backfill.py`. Those rows have `origin` `stats_backfill`: no choice distributions,
no request hash, and the ad row carries the job's total latency and tokens.

The orchestrator passes `JEV_RUN_ID` (and `JOB_DB_PATH` with `--db`) to the scorer and to the
canary, so each row carries its run.

Read it with:

| Endpoint | Returns |
|---|---|
| `GET /api/jev/calls` | Calls in time order, each with the job's "Check scoring" flags from that run (`job_flags` keeps only the newest run that flagged a job). Filters: `run_id`, `ref_id`, `base_url`, `kind`, `decision`, `tier`, `error` (`any`, `none` or a category), `since`, `until` (UTC). The summary covers every matching call: decisions and tiers count one working ad call per job; latency p50 and p95 count working calls. |
| `GET /api/jev/calls/{id}` | One call, the other call of its pair, the 16 ad questions, the run's "Check scoring" flags for the job, and `may_be_cut`. |
| `GET /api/jev/job-calls?ref_id=` | Every call for one job across runs. |
| `GET /api/jev/runs` | Runs that have calls. |
