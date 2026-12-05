---
title: "Duplicate ads match on exact text, so board headings and employer suffixes are stripped first"
date: 2026-11-23
branch: dev001/glassdoor-scrapling
id: l-013e6c1f
scope: repo
status: active
src: agent
touches:
  - tests/test_run_all.py
  - job_db.py
  - tests/test_soft_fingerprint.py
---

## Decided
- The duplicate key is title + employer + first 200 characters of the ad, compared for exact equality. It is not a hash and not fuzzy.
- Strip a leading "Job Description" (LinkedIn) or "AI Job Summary" (Indeed) heading, and the "in Australia" employer suffix, before comparing. Otherwise one ad on two boards looks like two ads.

## Tried and ruled out
- Fuzzy employer matching (e.g. "Commonwealth Bank of Australia" vs "Commonwealth Bank", "Brennan" vs "Brennan IT"): not done. It could merge different employers. The user was asked and has not decided.

## Watch out
- Each new board heading splits duplicates again. Add it to the heading list.
- tests/test_run_all.py is flaky under load. It failed on a different test each time, then passed 3 runs in a row.

In the code:
- job_db.py: soft_fingerprint, _BOARD_HEADING, _COMPANY_NOISE
- tests/test_soft_fingerprint.py
