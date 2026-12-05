---
title: Link intake registers first and scores only when a JEV key is set
date: 2026-11-14
branch: dev001/t16-url-intake
id: l-1f109765
scope: repo
status: active
src: agent
touches:
  - url_intake.py
  - api.py
  - web/src/domain/intake.ts
---

## Decided
Pasted job links are fetched, registered, then scored. Without a JEV key the link is registered but not scored, and its status stays New ("Not decided"). A link already in the register is reported as known and is not fetched or scored again.

## Tried and ruled out
- Scoring before registering. A failed score would then leave no row, so the user could not see what was attempted.
- Re-fetching known links to refresh them. It spends board requests and JEV calls for no new information.
- Marking an unscored link Skip. An unscored ad is not a rejection, so it stays New.

## Watch out
In the code: `url_intake.py` (`process`, `BOARD_HOSTS`, `MAX_URLS`), `api.py` (`intake`, route `/api/intake`), `web/src/domain/intake.ts`.
A blocked board page (for example Seek or Indeed refusing plain HTTP) shows `board_blocked` and is not registered. Check the board result before assuming a link was lost. The limit is 20 links per request.
