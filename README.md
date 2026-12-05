# job-hunter

**A job search pipeline. It collects job ads from several boards, scores each ad against a defined role scope, and tracks every application to its outcome.**

`Python 3.10+` · `FastAPI` · `React 19` · `TanStack` · `SQLite` · `Playwright` · `pytest`

---

## Summary

Job boards cannot filter by duties. job-hunter collects ads into one SQLite register. It scores each ad with fixed, repeatable questions. Code makes the final decision. Every human decision is locked. A later scrape or import cannot overwrite it.

## Highlights

- **Four job boards.** The system scrapes LinkedIn, Seek, eFinancialCareers and Indeed in parallel.
- **Repeatable scoring.** A language model answers fixed questions about each ad. Python code makes the decision.
- **Hard filters first.** Salary, contract type and work-rights rules skip an ad before any model call.
- **Locked decisions.** The statuses Passed, Applied, Interview and Rejected cannot be changed by scrape, import or reset.
- **Resumable runs.** An interrupted run is detected. You resume it from the step that failed.
- **Stability canary.** Golden ads are scored on every run. A drift in the model is reported.
- **Two interfaces.** A React and TanStack UI over a FastAPI backend. A Streamlit page reads the same register.

## Features

| Area | Capability |
|---|---|
| Collection | Parallel scrape pool with per-board limits, back-off on HTTP 403 and 429, and a shared browser cap |
| Deduplication | Identity by board and reference ID. A soft rule catches the same role on another board |
| Scoring | Two scores from 0 to 100. Fit and occupation scope, from the JEV model. Decision logic is in `jev_scorer.py` |
| Filters | Salary floor, contract and temporary roles, and citizen-only or clearance-only roles. Each is configurable |
| Register | One SQLite file. Status history records who changed each status: user, model, import or system |
| Operations | `run-all` and `auto-score` commands. Run log per run, `resume` after failure, and health checks |
| Analytics | Counts by status, board and keyword. A follow-up tracker flags applications with no reply after 14 days |
| Interface | React UI with a Runs page and an Inbox. FastAPI API on port 8000. Streamlit page as a second view |

## Architecture

```
  job boards ──► job_scraper.py ──► jobs.sqlite ◄── job_db.py
                                        │
                         pipeline.py   (one entry point)
                                        │
                    pack ──► jev_scorer.py ──► scores written back
                                        │
                  api.py (FastAPI) ◄──► web/ (React)
```

One SQLite file is the single register. Every other file reads it, writes it, or presents it.

## Install

### Prerequisites

| Tool | Version |
|---|---|
| Python | 3.10 or later |
| Node.js | 20.19 or later |
| Git | Any recent version |
| TypeSafe API key | Needed only for scoring |

### Steps

1. Clone the repository.

   ```powershell
   git clone https://github.com/4eyes-Beaver/job-hunter.git
   cd job-hunter
   ```

2. Create a Python environment and install the packages.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python -m playwright install chromium
   ```

   On macOS or Linux, use `python3 -m venv .venv`, then `source .venv/bin/activate`.

3. Create a file named `.env` in the root folder. Add your key.

   ```
   TYPESAFE_API_KEY=your-key-here
   ```

4. Create `local_only/candidate_profile.txt`. Write the profile text that the fit score uses. Without this file, the fit score ignores the profile.

5. Start the API in terminal 1.

   ```powershell
   uvicorn api:app --port 8000
   ```

6. Start the UI in terminal 2.

   ```powershell
   cd web
   npm ci
   npm run dev
   ```

7. Open `http://localhost:5173` in a browser.

8. Check the register from the command line.

   ```powershell
   python pipeline.py stats
   ```

The `.env` and `local_only/` paths are git-ignored. Do not commit them.

## Commands

| Command | Purpose |
|---|---|
| `python pipeline.py run-all` | Scrape, pack, score and archive in one run |
| `python pipeline.py auto-score --statuses New --max-jobs 20` | Score unscored rows. No scrape |
| `python pipeline.py runs` | List recent runs |
| `python pipeline.py run-all --resume <run_id>` | Continue a failed run from the failed step |
| `python pipeline.py stats` | Show counts by status |
| `python pipeline.py status --ref-id <id> --status Applied` | Set one job status. Locks are respected |
| `python pipeline.py export` | Write a filtered CSV to `exports/csv/` |

## Configuration

Set these in `.env`. Each value has a default.

| Variable | Default | Effect |
|---|---|---|
| `JOB_DB_PATH` | `database/jobs.sqlite` | Path to the register |
| `TYPESAFE_API_KEY` | none | Key for the scoring model |
| `SCRAPE_BOARDS` | Four boards | Boards to scrape. Glassdoor is off |
| `SCRAPE_PER_SITE` | `2` | Parallel tasks per board |
| `SCRAPE_MAX_BROWSERS` | `4` | Browsers on the machine at once |
| `JEV_MIN_SALARY_AUD` | `150000` | Salary floor. `0` turns it off |
| `JEV_ALLOW_CONTRACT` | off | Set `1` to keep contract roles |
| `JEV_NEEDS_SPONSORSHIP` | on | Set `0` to turn off the work-rights filter |

## Tests

```powershell
python -m pytest
```

The suite holds more than 350 tests. Scraper tests need the Playwright browser from step 2.

## Documentation

| Document | Content |
|---|---|
| `docs/OBSERVABILITY.md` | Run checks, canary and health rules |
| `anzsco_224712_scope.md` | Public occupation scope used by the scorer |
| `handbook.md` | Operator sequence and status rules |
| `docs/reports/jev-eval-2026-10-25.md` | Scoring method and measured accuracy |
| `BACKLOG.md` | Planned features |

## Status

Active development. The project is maintained by one developer.
