---
title: "Replaying stored JEV answers needs the answers re-wrapped, and the review of Pending Review is read-only until the user decides"
date: 2026-12-02
branch: chore/folder-cleanup
cost: { minutes: 6, tokens: 171577 }
id: l-7ed9351f
scope: repo
status: active
src: agent
---

## Decided
Batch review of Pending Review jobs (50 per batch, top of queue first) is read-only. Suggestions with grounding go to the user first. No status change or rule change before the user decides.

## Tried and ruled out
Calling jev_scorer.decide with the raw answers_json from jev_calls. It fails with "'float' object is not subscriptable".

## Watch out
In the code: jev_calls.answers_json holds bare values. Wrap each before decide(): noul questions as {"noul": p}, "family" as {"choice": name}, "fit" as {"score": s} (fit is the 0-4 level, decide multiplies by 25). Merge the latest "ad" and "fit" rows per job. All 255 Pending Review jobs on 2026-12-02 still accepted under current rules. The 8 duplicate pairs in the top 50 come from Indeed, LinkedIn and Seek copies of one ad.
