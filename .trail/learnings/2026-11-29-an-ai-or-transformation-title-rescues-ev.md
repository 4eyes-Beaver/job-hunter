---
title: "An AI or transformation title rescues a product-heavy job from the hard reject, but a plain process-improvement title does not"
date: 2026-11-29
branch: dev001/glassdoor-scrapling
id: l-9a1092a5
scope: repo
status: active
src: agent
touches:
  - jev_scorer.py
  - tests/test_jev_scorer.py
---

## Decided
- ex_product no longer rejects a job when the title has "AI", "transformation" or "automation". The job goes on to the family gate and the score. The user approved this on 2026-11-29 after the replay showed 3 wanted jobs lost to ex_product.

## Tried and ruled out
- Reusing the wide IMPROVE title pattern (it includes "process improvement"). It broke two existing tests (a disqualifier must still score zero; an import must map a reject to Skip), because a plain "Process Improvement Manager" title then slipped past ex_product.

## Watch out
- Test environment lacks fastapi and bs4, so 14 test files do not collect. Run tests/test_jev_*.py only.
- Edit scripts in a bash heredoc turn backslash-b into a backspace character. Build it with chr(92) and check with cat -A.

In the code: PRODUCT_RESCUE and the rescued set in jev_scorer.decide; tests in tests/test_jev_scorer.py.
