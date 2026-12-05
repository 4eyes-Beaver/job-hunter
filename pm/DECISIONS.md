# Decisions

This file is append-only.

- 2026-11-13: The UI folder is web/.
- 2026-11-13: The merge method is a move to web/ on a local job-ops-system branch, then git merge --allow-unrelated-histories. No force-push and no history rewrite.
- 2026-11-13: Delete the old ui/ folder.
- 2026-11-13: Keep the Streamlit app (app.py).
- 2026-11-13: Delete the leftover stacked branches and the merged branches in both repos. Turn on "Automatically delete head branches".
- 2026-11-13: Delete out.csv from job_hunter. Do not rewrite history.
- 2026-11-13: Add a pytest step to job_hunter CI.
- 2026-11-13: No branch protection, because the private repos have no GitHub Pro.
- 2026-11-13: out.csv removed from all history with git filter-repo. Old main 6a9abdd, new main ffb37ff. Branches deleted: feat/jev-hard-skip-filters, fix/canary-rules-aware-baseline, fix/jd-refetch-fallback, jev-scorer-update. Backup off GitHub.
- 2026-11-13: docs/screenshots/ removed from all history with git filter-repo. Old main b17aa86ba8b5d669c64db9c6df2d808ffb2aeca5, new main 97e05d7902a1376cb34a7c7b634c54d8e397a794. Branches deleted: chore/untrack-ak, docs/system-statechart, feat/api-for-job-ops-ui, feat/applied-forward, feat/jev-history, feat/jev-reject-skip, feat/phase1-quick-wins, feat/phase2-today-tokens, feat/phase3-impact, feat/review-lock-one-shot-unlock, feat/run-replay-api, feat/score-only, feat/scrape-concurrency, feat/status-counts, fix/cut-flag-confirmed, fix/full-descriptions, fix/interrupted-runs, fix/local-paths, fix/lock-cas-main, fix/no-glassdoor-default, fix/one-db-run-log, fix/recover-from-db, fix/run-failed-health, land/run-failed-health. Backup: /workspace/backups/job_hunter-pre-t013-20261113-1427.git. the owner confirmed in the DEV001 chat (card t28s2, 14:31 AEDT): "Yes, force-push job_hunter main to remove docs/screenshots/ and delete the 24 branches that hold it". .env_jev and .ak were left in history. No doc links needed fixing (none found). PR refs still hold the PNGs until GitHub Support purges them.
