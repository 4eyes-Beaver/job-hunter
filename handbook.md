# Job pipeline handbook

Run every command from the folder that contains `jobs.sqlite` and the `.py` files. Default DB path is `jobs.sqlite`. Default identity is `(base_url, ref_id)`.

## What this is

A local scrape → register → score → decide loop for Sydney permanent FT roles in the AUD 160k–250k band (LinkedIn has no max bucket, so the scrape leaves max blank there).

| File | Role |
|---|---|
| `pipeline.py` | One process: stats / pack / import / status / export / scrape / reset-scores. |
| `app.py` | Streamlit stages: How it works / Scrape / Score / Inbox / Analytics. |
| `job_scraper.py` | Pull LinkedIn, Seek, eFinancialCareers, Indeed. Glassdoor is off by default (see below). Insert only unseen `ref_id`s as `status=New`. |
| `job_db.py` | SQLite schema + identity helpers + status locks. Not a CLI. |
| `jobs.sqlite` | Source of truth. PK `(base_url, ref_id)`. |
| `export_jobs.py` | Filtered spreadsheet dump → `job.csv` / `exports/csv/`. |
| `export_score_pack.py` | Compact JSON for Chat (legacy single file). Prefer `pipeline pack`. |
| `score_prompt.md` | Scoring rubric. Paste into Chat *before* the pack. |
| `import_scores.py` | Write Chat JSON back onto `metadata_json`. Optional status write. |
| `update_status.py` | Manual `status` edits by `ref_id`. Locks unless `--force`. |
| `business_case.md` | Search design, keyword weeks, constraints. |
| `exports/` | Packs, scores, csv, snapshots. |

## Status values

| Status | Meaning | Locked? |
|---|---|---|
| `New` | Inserted, not scored. Eligible for a 100-row pack. | No |
| `Apply` / `Watch` | LLM suggestion or quick human call. | No |
| `Skip` | Skipped by JEV (score 0, decision `reject`) or by your own Skip action. | No |
| `Reviewed` | Human shortlist / pending closer look. Scores may still land. Status is not auto-changed. | Semi |
| `Passed` | You passed on it after a manual review. No automatic writer sets it. | **Yes** |
| `Applied` | Application sent. Stamps `applied_at` in metadata. | **Yes** (Interview / Rejected allowed without unlock) |
| `Interview` | Process live. | **Yes** (Rejected allowed without unlock) |
| `Rejected` | The employer rejected your application. Stamps `rejected_at`. | **Yes** |

`Passed` / `Applied` / `Interview` cannot be changed by scrape, score import, or `--reset`. Change them only in the UI (or `update_status.py` with an explicit unlock). `job.csv` is the operator sheet of record; sqlite was synced from it on 19 Sep 2026 (`Reviwed` → `Reviewed`).

Scraper never overwrites an existing row’s status. Known `ref_id`s are not re-fetched. Re-seen listings only bump `last_seen_at`. Same title + employer + first 200 characters of the JD on another board is not inserted (`SKIP soft-dupe`).

## Sequence

```
1. scrape          python pipeline.py scrape --week methods
2. inspect         python pipeline.py stats
3. pack            python pipeline.py pack          # New, ≤100 per file → exports/packs/
4. score offline   paste score_prompt.md + slice JSON into Chat
5. save            Chat output → scores.json  (or exports/scores/scores.json)
6. import          python pipeline.py import scores.json
                   # default: scores only; status column unchanged
7. human status    python pipeline.py status --ref-id … --status Reviewed|Passed|Applied|Interview
8. next scrape     known ref_ids skipped; Passed/Applied/Interview never overwritten
```

Do not use `--apply-status` as the default. That flag only moves unlocked rows (New / Watch / Apply / Skip).

## pipeline.py

```bash
python pipeline.py stats
python pipeline.py pack
python pipeline.py pack --status New --limit 100
python pipeline.py import scores.json
python pipeline.py import scores.json --apply-status
python pipeline.py status --ref-id 4454401364 --status Applied
python pipeline.py status --list-status New
python pipeline.py export --out exports/csv/job.csv
python pipeline.py reset-scores
python pipeline.py scrape --week methods
streamlit run app.py
```

`app.py` is Inbox / Score / Scrape / Analytics. Install with `pip install streamlit`. Status writes use the same locks as the CLI.

Do not score a pack exported from a different `jobs.sqlite`. `ref_id` only resolves against the DB you import into.

## CLI

### 1. Scrape

Occupation scope is `anzsco_224712_scope.md`. Keyword card `methods` is a recall net: official 224712 wording plus employer titles that often hide those duties (business improvement, operating model, continuous improvement). Boards cannot filter on the description. The duty gate is `score_prompt.md`. `banks` is a separate employer scrape into the same database, stamped `search_mode=banks`.

```bash
python job_scraper.py --week methods
python job_scraper.py --week banks --boards seek,indeed --limit 25
python job_scraper.py --week banks --banks "ANZ,Westpac" --boards seek,indeed
```

Preferred path is the **Scrape** page in `app.py` (`streamlit run app.py`), not this CLI. Same engine either way.

- `--week` selects the card. `methods` is the default recall net (LinkedIn, Seek, eFC, Indeed). `banks` is the Sydney employer roster (`banks_sydney.json`, Seek `at-this-company` + Indeed employer match; Glassdoor is dropped). `overflow` is the old short card; those queries are already on `methods`.
- Glassdoor is off on every card (Bank-only, ANZSCO 224712, AI Enablement): its search API returned 403 on all 47 queries on 25 Oct 2026. The scraper code stays. Turn it on for every run with `SCRAPE_BOARDS=linkedin,seek,efinancialcareers,indeed,glassdoor` in `.env`, or for one run with `--boards linkedin,seek,efinancialcareers,indeed,glassdoor`. The banks card never uses Glassdoor.
- Bank mode salary/date follows the operator Seek URL: 150000–250000, 31 days, full-time, All Sydney NSW. Keyword mode stays 160000–250000 and 30 days.
- `--banks` limits the roster by name. `--query` is extra, repeatable; it does not replace the card.
- `--limit` = cards per query per board (code default `50`).
- `--max-queries N` runs only the first N queries of the card. Use it for a smoke run.
- Progress: each keyword × board is one step. Console prints a bar, keyword i/N, board, elapsed, ETA. Same lines land in `logs/scrape_YYYYMMDD_HHMMSS_<card>.log` (start timestamp and card in the filename), `logs/scrape_latest.log`, and `logs/scrape_progress_<card>.json`. The card in each name lets cards run in parallel without overwriting each other.
- New rows: `status=New`. Also writes `exports/snapshots/jobs_new_<card>.json` of the *new* jobs from that run.
- Known `ref_id` in that cluster: skip JD fetch, no insert. Non-`New` rows are treated as already done.

Filters baked into the scrape (edit tunables at the top of `job_scraper.py`, not flags): last `FILTER_DAYS` (30), salary `FILTER_SALARY_MIN` 160000–`FILTER_SALARY_MAX` 250000 where the board allows a max. LinkedIn public search has no max bucket — leave it blank. eFC date facet is 1/3/7 days; 30-day cut is client-side. Hidden salary is kept.

### 2. Spreadsheet export

```bash
python export_jobs.py
python export_jobs.py --db jobs.sqlite --out job.csv
python export_jobs.py --days 30 --salary-min 160000
python export_jobs.py --salary-max 250000
python export_jobs.py --strict-salary
python export_jobs.py --allow-contract
python export_jobs.py --no-filter
```

Default filter: last 30 days, $160k–$250k, permanent FT, unknown salary **kept**. `--strict-salary` drops unknown pay. `--no-filter` dumps every row.

### 3. Score pack (Chat input)

```bash
python export_score_pack.py
python export_score_pack.py --status New --out score_pack.json
python export_score_pack.py --status New --limit 25 --desc-chars 4000
python export_score_pack.py --status ""            # all statuses
```

Default `--status New`. The JD is the full text. `--desc-chars N` cuts it to N characters for a Chat paste.

### 4. Import scores (Chat output)

Save Chat JSON as `scores.json` (array, or `{"results":[...]}`; fences and chopped tails are tolerated).

```bash
python import_scores.py scores.json
python import_scores.py scores.json --apply-status
python import_scores.py --reset

### 224712 batch CSV

`score_224712_batch.py` scores every `exports/packs/*.json`. Each finished CSV is written to `exports/packs/CSV/`. After the loop ends it imports them with the same rule as the Score dropbox (`ANZSCO_224712_SCORE` 0 → Skip, > 0 → Reviewed; Applied / Interview / Rejected stay put). Imported files move to `exports/packs/CSV/OLD_CSV/`. A file that fails the column check stays in `CSV/`. Set `AUTO_IMPORT = False` to write CSVs only.

```

Without `--apply-status`: writes `score`, `score_decision`, `score_reason`, `score_lane`, `score_signals` into `metadata_json`; **status column unchanged**.

With `--apply-status`: also sets `status` to `Apply` / `Watch` / `Skip` from `decision`, or from score bands (8+ Apply, 5–7 Watch, 1–4 Skip).

`--reset`: strip `score*` metadata keys and set every touched row back to `New`. Does not read a score file.

Match order: `ref_id` + source/cluster → `ref_id` in link/base_url → exact title+company. `[missing]` = not in *this* DB.

### 5. Manual status

```bash
python update_status.py --ref-id 4428932217 --status Reviewed
python update_status.py --ref-id 4428932217,94599919,24790724 --status Reviewed
python update_status.py '{"ref_id":"4428932217,94599919","status":"Reviewed"}'
python update_status.py --ref-id 4428932217 --status Reviewed --cluster linkedin
python update_status.py updates.json
python update_status.py --list-status Reviewed
python update_status.py --db /path/jobs.sqlite --ref-id 4428932217 --status Apply
```

Comma-separated `--ref-id` values share one `--status` (and optional `--cluster`). Same shape works inside JSON `ref_id`. `updates.json` is one object or a list of `{ref_id, status, cluster?}`. Ambiguous `ref_id` across boards requires `--cluster` (`linkedin` | `seek` | `efinancialcareers` | `indeed` | `glassdoor`).

## Decision rule (scoring, not scrape)

Apply only if at least two of: people leadership, ANZSCO 224712 / org-and-methods duty language, enterprise FS scale/brand. Skip senior IC. Prefer Accredited Sponsors. Grade gate lives in `score_prompt.md` (Manager / Senior Manager may Apply; Head / Director / VP do not).

## Diff-style checks

```bash
# row counts by status
python -c "from job_db import JobDB; db=JobDB('jobs.sqlite');
from collections import Counter; c=Counter(r['status'] for r in db.list_jobs());
print(dict(c), 'total', db.count_jobs())"

python update_status.py --list-status New
python update_status.py --list-status Apply

python export_jobs.py --no-filter --out all.csv
python export_jobs.py --out filtered.csv
```

Re-run scrape is incremental: compare `New` count before/after. Re-run import without `--apply-status` to refresh scores only. `--reset` then re-export pack if the rubric changed.
