---
title: A health fail on an accepted AI-titled engineering job is a false alarm from the rescue rule
date: 2026-12-02
branch: chore/folder-cleanup
cost: { minutes: 11, tokens: 111990 }
id: l-af0820f3
scope: repo
status: active
src: agent
touches:
  - run_health.py
---

## Decided
Nothing changed yet. Run 20261201_053631_0cf6 failed health only on review_contradiction, for job 96223451 (an AI Lead Architect title with family engineering).

## Tried and ruled out
Reading the canary warn, accept-rate warn and latency warn as the cause: all three are warn only and do not fail the run.

## Watch out
The scoring rule lets an engineering-family job with an AI or transformation title through to review. The health check does not know this rescue, so it flags every such accept as "disallowed family". More AI roles in the lane means more false fails, which can hide a real contradiction.
In the code: run_health.py (the accept and ALLOWED_FAMILIES check, near line 381) against jev_rules.judge (rescue = engineering and IMPROVE title). Fix: skip the family flag when the title matches the rescue pattern. Diagnosis only; the fix is not made.
