# Job Intelligence Pipeline

A personal operating system for a Sydney permanent financial-services job search.

Boards cannot filter on duties. This system treats scrape as a wide recall net, then uses scoring as the duty gate, and locks every human decision so a later scrape or import cannot overwrite it.

The target occupation is **ANZSCO 224712 Organisation and Methods Analyst**. The public scope of that occupation lives in `anzsco_224712_scope.md` (ABS 2022, Jobs and Skills Australia tasks, VETASSESS exclusions). Everything else in the pipeline exists to find, score, and track roles against that scope.

## Business purpose

| Need | How the system answers it |
|---|---|
| Do not re-read the same ad | Identity is `(base_url, ref_id)`. A known listing is not re-fetched. A soft duplicate (same title, employer, and first 200 characters of the description on another board) is not inserted. |
| Catch roles the boards cannot filter | Keyword scrape is a recall net: official 224712 wording plus the titles employers actually use (business improvement, operating model, continuous improvement). The duty gate is the scorer, not the board. |
| Prefer accredited sponsors and named employers | A separate bank roster (`database/banks_sydney.json`) scrapes Seek company pages and Indeed employer matches into the same database, stamped `search_mode=banks`. |
| Keep scoring honest | Fit Score and ANZSCO 224712 Score are separate numbers from 0 to 100. JEV (TypeSafe `jev-latest`) answers fixed yes/no, choice and 0-4 questions about the ad; `jev_scorer.py` makes the decision in code. `accept` (two or more core 224712 duties, no disqualifier, an allowed occupation family) gives a positive score and `Pending Review`. `reject` gives 0 and `Skip`. `unknown` (no description, or a failed JEV call) leaves a blank score and the status unchanged. The method and its measured accuracy are in `docs/reports/jev-eval-2026-10-25.md`. |
| Protect human decisions | `Passed`, `Applied`, `Interview`, `Rejected`, and `No Reply after applied` cannot be changed by scrape, import, or reset. |
| See the week in one place | Inbox for review, Analytics for counts and an Applied follow-up tracker. Applied rows older than 14 days promote to `No Reply after applied`. |

Salary band for the keyword card is AUD 160k–250k, permanent full-time, last 30 days. Many ads hide salary; unknown salary is kept unless a strict filter is requested. Most NSW and APS government roles are out of scope (citizenship or permanent residency required) and are not scraped.

## How the pieces connect

```
boards ── job_scraper.py ──► jobs.sqlite ◄── job_db.py
                                 │
                    pipeline.py (one entry point)
                     │        │         │
                     ▼        ▼         ▼
                  pack     import    status / export
                     │        ▲
                     ▼        │
              exports/packs/  │
                     │        │
         jev_scorer.py (JEV)
                     │
                     ▼
              scores written back
```

One SQLite file is the register. Every other file either writes into it, reads from it, or presents it.

| File | Role | Talks to |
|---|---|---|
| `job_db.py` | Register. Schema, status locks, queries, soft-dupe rule, path resolution. | `jobs.sqlite` |
| `job_scraper.py` | Recall net. LinkedIn, Seek, eFinancialCareers, Indeed. Glassdoor is off (blocked); `SCRAPE_BOARDS` in `.env` turns it on. | Inserts `New` rows through `job_db` |
| `scrape_pool.py` | Runs a card's (query, board) tasks side by side: `SCRAPE_PER_SITE` tasks per board (default 2) and `SCRAPE_MAX_BROWSERS` browsers on the machine (default 4, about 300–500 MB each), shared by every card through lock files in `logs/scrape_slots`. A board slot rests 16 s after each task. A 403/429 backs the board off (`SCRAPE_BLOCK_BACKOFF_S`, doubling) and `SCRAPE_BLOCK_LIMIT` refusals in a row (default 3) drop it for the run. One thread does every database read and write. `scripts/estimate_scrape_speed.py` replays run 20261025_035606_0067 through it. | `job_scraper.py` |
| `pipeline.py` | Operator entry point. `run-all`, `runs`, `scrape`, `pack`, `import`, `status`, `export`, `stats`, `dedupe`, `auto-score`. | Calls the engines above and below |
| `export_score_pack.py` | Legacy single-file pack for Chat. Prefer `pipeline.py pack`. | Reads `job_db`, writes JSON |
| `jev_scorer.py` | One-click scorer. Two JEV calls per job: ANZSCO 224712 duties, disqualifiers, occupation family and financial services on the ad alone; fit to candidate on profile plus ad. Decides in code. | Reads packs, writes CSV, imports into `jobs.sqlite`, archives to `exports/packs/OLD` |
| `jev_filters.py` | Three hard skip filters that run before JEV: salary under `JEV_MIN_SALARY_AUD` (default 150000, 0 = off) when the ad states a salary; contract, temporary, fixed-term or casual work (`JEV_ALLOW_CONTRACT=1` allows it); citizen or PR only, no sponsorship, baseline/NV1 clearance (`JEV_NEEDS_SPONSORSHIP=0` turns it off). A hit gives decision `reject`, score 0, status `Skip` and a `jev_reason` that starts `Hard skip:`. No JEV call. Unclear wording is a `flag:` in the reason, not a skip. Dry run: `python jev_filters.py --db database/jobs.sqlite`. | `jev_scorer.py` |
| `jev_key.py` | Loads the TypeSafe key at runtime from `TYPESAFE_API_KEY`, `JEV_API_KEY`, `.env`, or the key file (`TYPESAFE_KEY_FILE`, default `.ak`). `TYPESAFE_KEY_FILE` holds a path, not the key. Never prints it. Needs `pip install typesafe-sdk`. | `jev_scorer.py`, `orchestrator.py` |
| `import_scores.py` | Writes Chat or batch JSON back onto `metadata_json`. Status is unchanged unless `--apply-status`. | `job_db` |
| `update_status.py` | Manual status by `ref_id`. Respects locks unless `--force`. | `job_db` |
| `migrate_db.py` | One-off schema cleanup (drops the redundant `pk` metadata key). | `jobs.sqlite` |
| `migrate_jev_reject_to_skip.py` | Moves rows that the old rule (JEV reject → `Passed`) set to `Skip`. Dry-run by default; `--apply` writes a backup first. Ambiguous rows stay and are listed. | `jobs.sqlite` |
| `BACKLOG.md` | Planned features that are not in the active product (Generate CV). | Human |
| `migrate_add_financial_services.py` | Adds the nullable `jobs.is_financial_services` column and backfills roster banks. Dry-run by default; `--apply` writes a backup first. | `jobs.sqlite` |
| `jev_rubric.py` | Financial services roster match on `database/banks_sydney.json`. | Used by `jev_scorer.py` |
| `eval/` | Hand labels and the scripts that measure JEV accuracy and run-to-run stability (`eval/jev/`). | Human |
| `app.py` | Streamlit UI. Stages: How it works, Scrape, Bank jobs, Score, Inbox, Analytics. | Calls `pipeline.py` and `job_db` |
| `api.py` | FastAPI backend for the React UI. | `job_db`, `pipeline.py` |
| `anzsco_224712_scope.md` | Locked occupation scope. Public reference. | Read by the scorer and the operator |
| `handbook.md` | Operator sequence and status rules. | Human |
| `database/banks_sydney.json` | Sydney bank and payments roster for the bank scrape. | Read by `job_scraper.py` |


## Status model

| Status | Meaning | Protected |
|---|---|---|
| `New` | Inserted, not scored. Eligible for a pack. | No |
| `Pending Review` | Scored above zero, waiting for a person. | No |
| `Skip` | Skipped by JEV (score 0, decision `reject`) or by your own Skip action (hotkey S). | No |
| `Passed` | You passed on it after a manual review. No automatic writer sets it. | Yes |
| `Applied` | Application sent. Stamps `applied_at`. | Yes |
| `Interview` | In process. | Yes |
| `Rejected` | The employer rejected your application. | Yes |
| `No Reply after applied` | Auto-promoted from `Applied` when days open exceed 14. | Yes |
| `Watch` / `Apply` | Quick calls. Unlocked. | No |

Each status has one meaning. JEV never writes `Passed` or `Rejected`: a JEV reject is `Skip`, `Passed` is your pass, and `Rejected` is the employer's answer. A score import does not move a `Skip` row again (it moves only `New`, `Apply` and `Watch`), and Auto-score does not pack it. `Skip` is not locked, so you can move a JEV skip to any status without Unlock. Every `status_history` entry records who wrote it in `by` (`user`, `jev`, `import` or `system`).

To move rows that the old rule set to `Passed` over to `Skip`, run `python migrate_jev_reject_to_skip.py` (dry-run), then `--apply`. The script docstring has the detection rule.

Protected rows are never overwritten by scrape, import, or reset. `Applied` may move to `Interview` or `Rejected` without an unlock.

## Run everything at once

`python pipeline.py run-all` scrapes the **Bank-only**, **ANZSCO 224712**, and **AI Enablement** cards in parallel, packs `New` / `Apply` / `Watch`, runs the scorer, and counts a pack as done only after the scorer moves it to `exports/packs/OLD`. The Streamlit page **0 · Run all** starts the same command in the background and shows progress.

Ads saved with under 200 characters of description are asked for again after the scrape (5 attempts, backoff, then `gave_up`). To run only that step: `python job_scraper.py --refetch-missing-jd`. See `docs/OBSERVABILITY.md`, "Ads with no description".

Each run is a row in the `pipeline_runs` table. `python pipeline.py runs` prints the latest runs. To continue a failed run from the step that failed, run `python pipeline.py run-all --resume <run_id>`. Logs go to `logs/run_<run_id>_*.log`.

Useful caps for a short run: `--limit 3 --max-queries 1 --max-jobs 20`. `--parallel 1` scrapes one card at a time.

### Score only (no scrape)

`python pipeline.py auto-score` is the same run without the scrape step. It writes the same logs, run checks, `jev_calls` rows, canary and archive. `--statuses` picks which rows to pack: any of `New`, `Apply` and `Watch` (default all three). Locked statuses (`Passed`, `Pending Review`, `Applied`, `Interview`, `Rejected`) are refused, and so are statuses a score import keeps (`Skip`, `No Reply after applied`). `--max-jobs` caps the pack. To score only the New rows, at most 20 of them (PowerShell, from this folder):

```powershell
python pipeline.py auto-score --statuses New --max-jobs 20
```

The pack is written to `exports/packs/` and moves to `exports/packs/OLD` only when every job in it is scored and imported. A row already in a waiting pack is not packed again. The run's statuses are stored in its options, and its `pack_scope` check reads, for example, "Packed 20 of 41 New job(s), score only, no scrape, capped at 20". On the Runs page, **Score only (no scrape)** starts the same run. `POST /api/runs` takes `{"mode": "auto-score", "statuses": ["New"], "max_jobs": 20}`, and `GET /api/runs/pack-preview?statuses=New&max_jobs=20` returns the count it would pack.

### Interrupted runs

A run whose process stops before it finishes (the API's console closed or got Ctrl+C, the machine slept, the process crashed) is marked `failed` with the error `interrupted: the API or process stopped` and a `run_outcome` fail check. The API does this when it starts and each time `/api/runs` or `/api/runs/live` is read; `run-all` does it before it claims a run. Continue it with **Resume** on the Runs page or `python pipeline.py run-all --resume <run_id>`. The run counts as alive while its pid exists and it writes `updated_at` at least every 10 minutes (it writes every 30 seconds).

The API starts runs in their own process group (`CREATE_NEW_PROCESS_GROUP` on Windows, a new session elsewhere), so stopping the API does not stop the run.

## Weekly loop

```
1. scrape     python pipeline.py scrape --week methods
              python pipeline.py scrape --week banks
2. inspect    python pipeline.py stats
3. score      one-click auto-score, or pack then Chat
4. review     Inbox: Pending Review → Passed / Applied
5. track      Analytics: Applied follow-up, overdue at 14 days
```

Auto-score packs `New` / `Apply` / `Watch` (or the `--statuses` you pick) into slices, runs Fit + conditional ANZSCO, imports the result (`0` → `Skip`, above `0` → `Pending Review`), and archives the packs.

Manual path: `pipeline.py pack` writes slices under `exports/packs/`. Paste the scoring prompt and a slice into Chat, save the JSON, then `pipeline.py import`.

## Application pack

The CV, cover letter and LinkedIn note are written by Claude Code in the `assets/apply_desk` sandbox, fed by a queue. The register only adds a job to the queue. See `.trail/learnings` (sandbox decision).

## Run locally

This guide starts the React UI (`web/`) on your machine. Python 3.10 or later and Node.js 20.19 or later are required. Commands are for Windows PowerShell. On macOS or Linux, use `source .venv/bin/activate` and `cp` instead.

### Step 1. Install the Python packages

Run this in the root folder (the folder that holds `api.py`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Step 2. Point the API at your database

The API reads one SQLite file. Its path is set by `JOB_DB_PATH`. The API reads this variable from `.env.local` or `.env` in the root folder. Both files are git-ignored. Create `.env.local` in the root folder with one line:

```
JOB_DB_PATH=E:\path\to\your\jobs.sqlite
```

Use an absolute path. The database is a local file on your machine. No cloud database is used.

If `JOB_DB_PATH` is not set, the API uses `database/jobs.sqlite` in the root folder. If that file does not exist, the API creates an empty one. An empty database shows no jobs.

### Step 3. Start the API (terminal 1)

```powershell
uvicorn api:app --port 8000
```

Check that the API runs. Open http://127.0.0.1:8000/api/health. The page shows `{"ok":true}`.

Run the API without `--reload` when you start runs from it (see below).

### Step 4. Start the UI (terminal 2)

```powershell
cd web
npm ci
npm run dev
```

Open http://localhost:5173 in a browser.

The UI and the API are two processes on two ports. They are not combined. The Vite dev server on port 5173 sends every `/api` request to the API on port 8000. The browser only opens port 5173. The API address is `JOB_API_URL` in `web/.env.local`. The default is `http://127.0.0.1:8000`. Set it only if the API uses another port.

### Streamlit UI (older)

The Streamlit page reads the same database directly. It does not use the API:

```powershell
streamlit run app.py
```

### Command-line check

```powershell
python pipeline.py stats
```

Do not use `--reload` when you start runs from the API. With `--reload`, saving any `*.py` file under the folder restarts the API. On Windows the restart and a Ctrl+C both send `CTRL_C_EVENT` to every process attached to that console. Before job_hunter `51904a1`, the API's liveness check also sent it. It called `os.kill(pid, 0)`, and on Windows signal 0 is `CTRL_C_EVENT`. That is what stopped the run on 25 Oct 2026: it ended with `KeyboardInterrupt` 4 seconds after it started, and no `.py` file had changed. Use `--reload` only for API development with no run going.

The database, packs, scores, and personal prompts are **not in this repository**. Keep them in a private working directory that is never a git remote, and point the scripts at that path. Do not copy them into this tree to make the relative paths work.

Expected private files (kept off GitHub, including private repos):

- `jobs.sqlite` and any CSV export of it
- score packs under `exports/`
- the personal fit prompt and CV source
- `.env` with API keys

## What this repository is not

It is not a job board, and it is not an application sender. It does not store a resume, contact details, or an application history. Those stay on the operator's machine. This tree is the code and the public occupation reference only.
