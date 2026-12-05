---
name: apply-desk
description: Use when changing the apply desk (queue.csv, In queue status, assets/apply_desk sandbox) or the CV, cover letter and LinkedIn note flow. Holds the confirmed decisions so they are not asked again.
---

# Apply desk (decided by user, 2026-12-01)

- The app writes only `inbox/` and `queue.csv`. Claude Code writes `out/` and `Old/`. The app reads them only.
- Status In queue is set only by `POST /api/apply-desk/queue`. Do not allow it on `/api/status`. Auto-pass skips it.
- Leave the queue: remove before start restores the old status; done goes to Apply; Applied is always a manual user move.
- One job per Claude Code session. `/next`, then `/clear`. Sandbox `CLAUDE.md` stays at 60 lines or fewer.
- Grill: at most 5 questions. New facts enter Master_Resume.json only after the user confirms (change_log, schema_version).
- Hard fact gate. Override needs a typed reason, saved in result.json.
- LinkedIn note: 300 characters or fewer. No name known: `[Name]`, never guess, report the gap.
- CV: text PDF, 3 pages or fewer. Cover letter rules come from skill your cover-letter standard skill.

## Errors to avoid
- Do not make a GET route write. Sync is a POST.
- A bash heredoc with an odd apostrophe broke a whole command: write files with the Write tool.
- Do not rebuild apply_pack or call an LLM from the app to write documents.
