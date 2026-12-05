---
title: Intake reads the full LinkedIn ad and retries ads that came in short
date: 2026-11-14
branch: dev001/t16-url-intake
id: l-69ecd646
scope: repo
status: active
src: agent
touches:
  - job_db.py
  - tests/test_url_intake.py
  - url_intake.py
  - jev_calls.py
---

## Decided
A public LinkedIn page keeps the full ad text in the description block, not in the summary meta tag. Intake reads that block when the page has no JSON-LD. A row left New with a short description is fetched again when the link is sent again. Every other known row is final.

## Tried and ruled out
- Passing kind "intake" to the call log. The table only allows "ad" and "fit", so the write fails with IntegrityError. The warning prints, and the row is lost without an error.
- Treating every New row as retryable. A New row with a full ad may be scored "unknown", so a retry would spend JEV calls again.

## Watch out
In the code: `url_intake.py` (`parse_posting`, `_unscored_short`, `process`), `job_db.py` (`replace_description`), `jev_calls.py` (`SCHEMA`, `call_kind` check).
The first run of a link can register it with a short ad. The log then says "Description too short ... send the link again to retry". Sending it again fetches the page and scores it. A link scored before this fix has no call-log rows.
