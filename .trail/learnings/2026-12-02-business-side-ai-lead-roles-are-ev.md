---
title: Business-side AI lead roles are allowed as their own family and may highlight; searches stay Sydney only
date: 2026-12-02
branch: chore/folder-cleanup
cost: { minutes: 5, tokens: 26266 }
id: l-64abaf82
scope: repo
status: active
src: agent
touches:
  - tests/test_jev_scorer.py
  - run_health.py
  - jev_scorer.py
  - jev_rules.py
  - job_scraper.py
---

## Decided
Added family ai_delivery_enablement (allowed, can reach highlight). Eight AI Lead style queries added to the AI Enablement card. Sydney only: the Melbourne remote role was a one-off. No recruiter-message intake.

## Tried and ruled out
Widening the IMPROVE title pattern: an earlier learning shows it breaks other tests. A recruiter-message intake path: the user does not need it.

## Watch out
The rules fingerprint changed, so the next canary run warns. Replay the labelled jobs before `python run_health.py --rebaseline-canary`.
In the code: jev_scorer.py FAMILIES, jev_rules.py ALLOWED_FAMILIES, job_scraper.py AI Enablement list, run_health.py review_flags.
