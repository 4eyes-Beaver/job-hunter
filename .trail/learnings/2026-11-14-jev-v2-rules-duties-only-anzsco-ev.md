---
title: "JEV v2 rules: duties-only ANZSCO, title gates, blended score, no min-core gate"
date: 2026-11-14
branch: dev001/jev-v2-rules
id: l-276219a7
scope: repo
status: active
src: agent
touches:
  - jev_filters.py
  - jev_scorer.py
  - run_health.py
  - tests/test_jev_calls.py
  - tests/test_jev_filters.py
  - tests/test_jev_scorer.py
  - tests/test_lock_stories.py
  - tests/test_run_all.py
  - tests/test_run_health.py
  - tests/test_status_meanings.py
---

## Decided
- ANZSCO 224712 is scored from duties answers only. Title rules (Analyst, Business Analyst below Senior, risk/compliance title) are separate gates in jev_rules_v2.py.
- line_or_executive_manager, project_program_management, client_consulting and operations_processing families are allowed. Engineering family with a process, AI enablement or transformation title goes to review, never highlight.
- Contract work is wanted. "No sponsorship" and "full work rights" are flags. Only explicit citizen/PR-only or citizenship-linked clearance skips. Sponsorship text forces highlight.
- Score = 0.6 fit + 0.4 ANZSCO. Highlight at 60, review at 40, else skip. Min-core gate is gone.

## Tried and ruled out
- Keeping the min-core gate: on the labelled jobs it cut wanted jobs shown from 87 to 63 of 111.

## Watch out
- run_health replays decisions from stats rows. It needs the title (added to pack_stats), but not the ad text, so a sponsorship boost or domain cap is not replayed.
- match_tier.py, the SQL tier and web tier.ts still use the old two-score rule. The v2 tier lives only in jev_rules_v2.judge.
In the code: jev_rules_v2.py, jev_scorer.decide, jev_filters.visa_hit.
