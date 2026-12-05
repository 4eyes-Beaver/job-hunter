# Gap analysis: job_hunter vs career-ops (2026-11-30)

Source: `career-ops/modes/README.md` (read only). career-ops was not changed.
Based on its mode list. I did not run it. Verify a gap before building.

## Already covered (in job_hunter)
- Job discovery: scrape of SEEK, LinkedIn, Indeed, eFinancialCareers, Glassdoor (scan, batch).
- Score and queue: JEV with fit score (oferta, triage).
- Tracker and statuses, impact and conversion by fit band (tracker, partly calibrate).
- CV, cover letter and LinkedIn message built by the system (pdf, cover, contacto).
- Follow-up reminders, No Reply 14 days, Likely Auto-Filtered 30 days (followup).

## Gaps, ranked by value for the 20 applications/week target
| # | career-ops mode | What it adds | job_hunter today | Effort |
|---|---|---|---|---|
| 1 | `outcome`, `patterns`, `calibrate` | Rejection reason and referral fields feed a "do scores predict outcomes" report | Pending task: reason and referral fields. Conversion by fit band exists | S-M |
| 2 | `oferta` Block G, `check-liveness` | Detect ghost or closed ads before you apply | None | M |
| 3 | `apply` + application answers | Draft answers to form questions per job (never submit) | "Prepare application" step pending | M |
| 4 | `reply-watch` | Read employer replies (Gmail) and update status | Status set by hand | M |
| 5 | `triage` | Fast first-pass score before full scoring | Fit score runs on all New jobs | S |
| 6 | `discover` + ATS boards | Scan employer ATS boards (Greenhouse, Lever, Workday) directly | Job boards only | L |
| 7 | `upskill`, `titles` | Skill gaps and adjacent titles across the pipeline | JEV stores 30 keywords match/gap; no report | S |
| 8 | `interview-prep`, `interview-redflag`, `offer-prep` | Company intel, red flags, contract reading | None | M each |
| 9 | `ats` | ATS parse check of the built CV | Resume score skill exists outside the app | S |
| 10 | `batch-tailor` | Tailor CVs in bulk for the Apply queue | One at a time | M |
| 11 | `retro`, DATA_CONTRACT | System layer vs user layer; session corrections become rules | Skills and trail do this by hand | S |
| 12 | `backup.mjs` | Scheduled backups | Manual DB backups | S |

## Not needed
Multi-language modes (ar, de, fr, ja, ...), plugin registries, Cursor/Codex/Gemini wrappers, sponsor and community scripts, `latex`, `proposal` (Upwork).

## Suggested next three
1. Rejection reason + referral fields with a patterns view (#1).
2. Liveness check before Apply (#2).
3. Scheduled DB backup (#12): cheap and protects 25k rows.
