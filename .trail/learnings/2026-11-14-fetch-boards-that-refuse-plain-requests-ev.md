---
title: "Fetch boards that refuse plain requests through the scraper's own search API, not Firecrawl"
date: 2026-11-14
branch: dev001/t17-intake-fetch-and-test-isolation
id: l-5b751aeb
scope: repo
status: active
src: agent
touches:
  - url_intake.py
---

## Decided
Indeed (403) and eFinancialCareers (405) ads are fetched through the scraper's own search API. Seek and LinkedIn are read from the page. The user chose this and dropped Firecrawl as a fallback.

## Tried and ruled out
Firecrawl as a fallback fetch. It reads both pages, but the user does not want the extra service.

## Watch out
The search API returns only ads that match its keywords and a one-year window, so an old or off-topic ad may not be found. Intake then reports a fetch failure.
In the code: url_intake.py (_indeed_job, _efc_job).
