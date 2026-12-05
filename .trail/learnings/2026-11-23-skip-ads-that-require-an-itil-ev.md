---
title: "Skip ads that require an ITIL certificate or medical-industry experience, but keep OR lists and general health roles"
date: 2026-11-23
branch: dev001/glassdoor-scrapling
id: l-f797e20c
scope: repo
status: active
src: agent
touches:
  - jev_rules.py
---

## Decided
- A required ITIL certificate is a skip. An OR alternative or a "desirable" line keeps the job.
- Required experience in a medical-only industry (medical device, ISO 13485, 21 CFR, MDSAP, TGA, FDA, medical records, clinical trial, pharmaceutical) is a skip. A line that also names banking, finance, payments, insurance, wealth, fintech or consulting keeps the job, because ads write OR lists.
- General health or aged care is NOT zero overlap: the user applied to an aged-care role whose ad says "Aged Care or Health organisations".

## Tried and ruled out
- Words "similar", "equivalent", "technology" and "government" as rescue words: "similar Quality role within the medical device industry" and "medical technology" slipped through.
- "NSW Health", "hospital", "health organisation" in the zero-overlap list: it skipped the aged-care job the user had applied to.
- Replay on the production DB checks the rules: 0 hits on Applied, Interview, No Reply, Rejected and Pending Review.

## Watch out
- The 20-22 Nov runs used a branch without jev_rules.py, so v2 never ran. Check the run branch has the file before judging a leak.
- A regex edit script inside a bash heredoc turned a double backslash into a backspace character (word boundary lost, "tga" matched "mortgage"). Edit regex lines with the Edit tool and run the tests.

In the code:
- jev_rules.py: requirement_gate(), CERTIFICATE, ZERO_OVERLAP, OVERLAP, OR_ALTERNATIVE; called in judge() after the title gates.
- tests/test_jev_gates.py
