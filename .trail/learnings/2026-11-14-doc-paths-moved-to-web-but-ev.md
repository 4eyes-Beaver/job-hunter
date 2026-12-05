---
title: "Doc paths moved to web/, but provenance refs to the old repo stay"
date: 2026-11-14
branch: dev001/t4-doc-links
id: l-8e84e004
scope: repo
status: active
src: agent
touches:
  - web/CONTEXT.md
  - match_tier.py
  - docs/statechart/system/README.md
  - docs/statechart/system/System.tla
  - web/docs/statechart/runs/Runs.tla
  - pm/DECISIONS.md
---

## Decided
- Path references to the old UI repo now say web/, because the UI moved there in T2. Examples: the statechart TLA comments, web/CONTEXT.md, match_tier.py.
- Provenance notes that cite commits in the old repo (for example job-ops-system a9bb52c) stay as they are. Those commits exist only in the old repo, so the note is still true.
- The components.mmd diagram label stays. Its PNG would need a re-render.

## Tried and ruled out
- Rewriting every "job-ops-system" mention. That would change provenance notes and the append-only pm/ records, and would hide where a claim came from.

## Watch out
- Changing a doc path does not change the code. Run the tests that import the file anyway, because a docstring edit can still break a module.

In the code: docs/statechart/system/README.md, docs/statechart/system/System.tla, web/docs/statechart/runs/Runs.tla, web/CONTEXT.md, match_tier.py, pm/DECISIONS.md
