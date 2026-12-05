---
title: An application with no answer after 30 days becomes Likely Auto-Filtered
date: 2026-11-29
branch: dev001/glassdoor-scrapling
id: l-4ff44c4e
scope: repo
status: active
src: agent
touches:
  - api.py
  - impact.py
  - job_db.py
  - tests/test_api.py
  - web/src/api/schema.d.ts
  - web/src/domain/__tests__/domain.test.ts
  - web/src/domain/__tests__/impact.test.ts
  - web/src/domain/status.ts
---

## Decided
- Applied over 14 days is No Reply after applied. Over 30 days it becomes Likely Auto-Filtered (user decision, 2026-11-29).
- Follow-up reminders stop only at Likely Auto-Filtered. It still counts as an application with no reply.
## Watch out
- Old test fixtures with a date in 2020 now land in Likely Auto-Filtered, not No Reply.
In the code: job_db.py promote_no_reply, AUTO_FILTERED_AFTER_DAYS; web/src/domain/status.ts.
