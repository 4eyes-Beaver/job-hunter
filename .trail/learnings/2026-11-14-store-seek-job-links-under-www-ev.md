---
title: Store Seek job links under www.seek.com.au only
date: 2026-11-14
branch: dev001/t16-url-intake
id: l-d5710112
scope: repo
status: active
src: agent
touches:
  - job_db.py
  - tests/test_url_intake.py
  - url_intake.py
---

## Decided
Seek links are stored under www.seek.com.au. Intake rewrites au.seek.com links to that host before parsing, because the stored rows use that host.

## Tried and ruled out
Storing links as pasted. Otherwise a link pasted as au.seek.com creates a second row for the same listing, and the duplicate check misses it.

## Watch out
In the code: url_intake.py canonical_link, SEEK_HOST; test_seek_alias_host_is_stored_under_the_standard_host.
Of 3,526 Seek rows in the local_only database, 3,525 use www.seek.com.au. New Seek code must use the same host, otherwise the duplicate check misses matches.
