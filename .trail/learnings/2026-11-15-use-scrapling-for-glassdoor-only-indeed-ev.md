---
title: Use Scrapling for Glassdoor only; Indeed and eFinancialCareers keep their API route
date: 2026-11-15
branch: dev001/glassdoor-scrapling
id: l-ea602adb
scope: repo
status: active
src: agent
touches:
  - job_scraper.py
  - requirements.txt
---

## Decided
Scrapling is used for Glassdoor only. Indeed and eFinancialCareers already work through their API calls, so they are not moved to Scrapling and no plain-text page scrape is tried on them. Reason: moving working boards adds risk for no gain.

## Tried and ruled out
- Scrapling for all three boards: larger change, puts the two working boards at risk.
- Spike-only first: Glassdoor was tested in a throwaway script, then wired in.
- Scrapling for Glassdoor job descriptions: the job page and the detail endpoint return a 403 "Security | Glassdoor" page that Scrapling does not clear. Descriptions stay empty and the existing re-fetch retries them.

## Watch out
`scrapling install` can stop before the browser download. Run `patchright install chromium` in the venv.

In the code: job_scraper.py (scrape_glassdoor wraps _scrape_glassdoor_in_page in StealthyFetcher), requirements.txt, branch dev001/glassdoor-scrapling.
