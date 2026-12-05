# Glossary

This file names every screen, control and button in the UI. Each row gives the
name as shown, where it is, what it does, the job_hunter endpoint it calls, the
component file and its states.

The `Id` column holds the `data-testid` or `aria-label` the control carries.
`tests/glossary.test.ts` fails when a button has neither, or when an id or label
in `src/` is not in this file. Run it with `npm run check:glossary`. Text in
angle brackets (`<key>`) stands for a value filled in at run time.

All endpoints are in `job_hunter/api.py`. All component paths are under `src/`.

## Screens

| Name shown | Where | What it does | Endpoint | Component | States |
|---|---|---|---|---|---|
| Dashboard | Sidebar, Work | KPIs, last run, scorer state. Each KPI links into a filtered register view. | `GET /api/facets`, `GET /api/analytics`, `GET /api/runs`, `GET /api/runs/live`, `GET /api/scoring` | routes/DashboardPage.tsx | loading; API down (error box with Retry) |
| Job register | Sidebar, Work | Server-side filtered, sorted, paginated grid of all jobs with an evidence drawer and keyboard triage. | `GET /api/jobs/v2`, `GET /api/facets`, `GET /api/meta` | routes/register/RegisterPage.tsx | loading; empty ("No rows match these filters"); error with Retry |
| Runs | Sidebar, Pipeline | Starts `orchestrator run-all`, shows live progress (2 s polling), history and logs. Replaces the old Scrape pages. | `POST /api/runs`, `GET /api/runs/live`, `GET /api/runs`, `GET /api/runs/{run_id}/log`, `POST /api/runs/{run_id}/resume` | routes/RunsPage.tsx | idle; starting; live; failed at a step; done; API down |
| Scoring & eval | Sidebar, Pipeline | Scorer preflight, eval runs, fit-CSV and chat-JSON imports. | `GET /api/scoring`, `POST /api/import/fit-csv`, `POST /api/import/scores-json` | routes/ScoringPage.tsx | preflight failed (key missing); import error |
| Analytics | Sidebar, Insight | Counts by status, board, lane; funnel; applications tracker; explicit No Reply move. | `GET /api/analytics`, `POST /api/maintenance/promote-no-reply` | routes/AnalyticsPage.tsx | loading; error with Retry |
| JEV history | Sidebar, Pipeline | Every stored JEV call. Batch mode (`/history`): one run's calls in a table with decision, tier, error and latency summaries. Single mode (`/history/<callId>`): the call as a diagram (inputs → JEV → outcome), the 16 ad answers, and the job across runs, with Replay. `/history/job/<refId>` opens a job's newest call. | `GET /api/jev/runs`, `GET /api/jev/calls`, `GET /api/jev/calls/{id}`, `GET /api/jev/job-calls` | routes/history/HistoryPage.tsx, routes/history/CallPage.tsx | loading; no stored calls; no rows match; call not found; rebuilt from run stats (older runs) |
| System map | Sidebar, Pipeline, under Runs | The whole pipeline as one map: sources → scrape → register → JEV lanes → status → triage → applied → outcome, with live counts. Click a node for what it is, the code that owns it, and a link to the filtered Register, Runs or JEV history. Pick a run (the 10 newest, or search all) and Replay run plays it in 10 s or less, with lamps and counts moving in proportion to the real run. | `GET /api/facets`, `GET /api/meta`, `GET /api/analytics`, `GET /api/runs`, `GET /api/runs/live`, `GET /api/runs/{run_id}/events`, `GET /api/runs/{run_id}/checks` | routes/system-map/SystemMapPage.tsx, routes/system-map/SystemMapView.tsx, domain/systemMap.ts | loading; no run yet (replay off); replaying; paused; estimated timeline; reduced motion (end state, step through); a count the API does not give shows "-" with a tooltip |
| Settings | Sidebar, System | API base URL, theme, density, lock rules, hotkeys. | `GET /api/health`, `GET /api/meta` | routes/SettingsPage.tsx | API down shows in the health line |

## App shell

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Main navigation | Left sidebar | Links to the seven screens. The register link shows the total job count. | `GET /api/facets` | components/AppShell.tsx | current page is marked with the accent | `Main` |
| Decide count (amber ●) | Sidebar, right of Dashboard | Jobs in Pending Review that wait for your decision. Hidden at 0. | `GET /api/facets` (`work_queue.decide`) | components/AppShell.tsx | hidden at 0; amber dot and count | `nav-decide`, `<n> jobs to decide` |
| API connected / API not reachable | Sidebar footer | Health dot plus text and the API version. Links to Settings. | `GET /api/health` (every 15 s), `GET /api/meta` | components/AppShell.tsx | checking (grey ●); connected (green ●); not reachable (red ●) | `health-dot` |
| Last run: run failed / checks passed / warnings / checks failed / not checked | Sidebar footer, above the API dot | Health of the newest finished run: a dot plus words. A failed run reads "run failed" whatever its checks say. The tooltip and label give the counts. Links to Runs. | `GET /api/health/checks` (every 60 s) | components/AppShell.tsx | hidden before the first finished run; run failed (red ●); ok (green ●); warn (amber ●); fail (red ●); not checked (grey ●) | `run-health-dot`, `Last run: <health>. <summary>` |
| Live run pill | Page header | Run id, state and scoring % while a run is live. Links to Runs. | `GET /api/runs/live` | components/AppShell.tsx | hidden when idle; pulses when live (no pulse under reduced motion); stale (`data-stale`, dim dot, "last seen <state> · API not reachable") when the live poll fails | `live-run-pill` |
| Command palette | Ctrl+K or ⌘K anywhere; the search button in the page header | Go to any page, run an action (New run, Score only, Work queue, Follow-ups due, Replay last run) or open a job by title or company. Arrow keys move, Enter runs, Esc closes. Focus stays inside while open. Rules in domain/palette.ts. | `GET /api/jobs/v2` (job search, 2+ characters) | components/palette/CommandPalette.tsx | closed; open; searching jobs; no match | `palette`, `palette-input`, `Search pages, actions and jobs`, `palette-list`, `Commands`, `palette-item`, `palette-empty` |
| Open the command palette | Page header, right | Opens the command palette. Shows the shortcut. | – | components/palette/CommandPalette.tsx | – | `palette-open`, `Open the command palette` |
| Version banner | Top of page | Warns when the API's `api_version` is older than the UI needs. | `GET /api/meta` | components/AppShell.tsx | hidden when versions match | – |
| Notice | Bottom right toast | Shows results such as "2 moved · 1 kept locked". | – | components/Notices.tsx | info; error | `notice` |
| Notice action | Inside a notice | Runs the notice's action, for example Undo. | `POST /api/status/bulk` (for Undo) | components/Notices.tsx | – | `notice-action` |
| Dismiss notice | Inside a notice | Closes the notice. | – | components/Notices.tsx | – | `Dismiss notice` |
| Retry | Any error box | Refetches the failed query. | the failed query | components/ErrorState.tsx | shown only on error | `error-retry` |

## Dashboard

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Today | Dashboard, first section | Three queues of what waits on you: Decide (Pending Review, and how many are borderline), Unblock (a failed run, a blocked scorer, database problems, New jobs not scored), Follow up (applications with no reply after N days, interviews). A queue with nothing in it collapses to one grey line. Each line links to the filtered view. Rules in domain/today.ts. | `GET /api/facets` (`work_queue`), `GET /api/runs`, `GET /api/scoring`, `GET /api/integrity` | routes/DashboardPage.tsx, domain/today.ts | loading; nothing today (one ✓ line); a queue empty (`data-empty="true"`) | `Today`, `today`, `today-loading`, `today-empty`, `today-<queue>` (`today-decide`, `today-unblock`, `today-follow_up`), `today-line-<line>` (`today-line-decide-review`, `today-line-decide-borderline`, `today-line-unblock-run`, `today-line-unblock-scorer`, `today-line-unblock-db`, `today-line-unblock-new`, `today-line-follow-applied`, `today-line-follow-interview`) |
| Pending review by tier | Dashboard, under Today | Pending Review count per match tier. Each tile opens the Work queue filtered to that tier (`/register?view=queue&tier=<tier>`). | `GET /api/facets` (`tier_by_status`) | routes/DashboardPage.tsx | loading shows "–" | `Pending review by tier`, `review-tiers`, `review-tier-<tier>` (`review-tier-top`, `review-tier-highlight`, `review-tier-review`, `review-tier-below`) |
| Pipeline | Dashboard, below Today | Heading over the KPIs, status counts and match tiers. Muted: telemetry, not a to-do. | – | routes/DashboardPage.tsx | – | `pipeline-heading` |
| KPI tile | Dashboard top row | Count with a link to the matching register view. | `GET /api/facets` | routes/DashboardPage.tsx | loading shows "–" | `kpi` |
| Database problems | Dashboard, above the KPIs | One line when a database check is not ok: the first problem and "and N more". Details opens every check with what to do (recover-scores). A status region, not an alert. | `GET /api/integrity` | components/IntegrityAlert.tsx | hidden when all ok; warn (amber); fail (red); closed (default); open | `Database problems`, `integrity-alert`, `integrity-details`, `integrity-first` |
| Jobs by status | Register, under the views; Dashboard, under the KPIs | One chip per status in the database with its exact count, plus All. They always add up to All. The views (Work queue, Shortlist, Live) group some statuses and are not meant to add up. In the register a chip filters by that one status; on the Dashboard it opens the register filtered. A status the UI does not know still shows and counts. | `GET /api/status-counts` | components/StatusChips.tsx | hidden while loading; a warning when the chips do not add up to All | `Jobs by status`, `status-chips`, `status-all`, `status-chips-total`, `status-<status>` |
| Chips do not add up | Inside Jobs by status | Shows only when the status counts and All differ. | `GET /api/status-counts` | components/StatusChips.tsx | hidden when they agree | `status-chips-gap` |
| Status counts | Dashboard | The section that holds Jobs by status. | `GET /api/status-counts` | routes/DashboardPage.tsx | | `Status counts` |
| Last run | Dashboard | State and time of the latest run. | `GET /api/runs` | routes/DashboardPage.tsx | no runs yet | `Last run` |
| Scorer | Dashboard | Preflight result in words. | `GET /api/scoring` | routes/DashboardPage.tsx | checking (grey, not red); ok; key missing; could not check (error text and Retry) | `Scorer`, `scorer-checking`, `scorer-error`, `scorer-retry` |
| Match tiers | Dashboard, below the KPIs | Job count per match tier over all jobs. Each tile opens the register on All, filtered to that tier. | `GET /api/facets` (`by_tier`) | routes/DashboardPage.tsx | loading shows "–" | `Match tiers`, `tier-counts`, `dash-tier-<tier>` (`dash-tier-top`, `dash-tier-highlight`, `dash-tier-review`, `dash-tier-below`) |
| New run | Dashboard header, right | Opens Runs with the New run drawer open (`/runs?new=run`). | – | routes/DashboardPage.tsx | – | `dash-new-run` |
| Decide panel | Today, left (priority panel, cyan lamp) | Pending Review count, a bar per match tier, and the next five jobs by tier. Each row has Apply, Watch, Pass and Skip. Keys: J/K move, A/W/P/S decide, U undo. | `GET /api/jobs/v2`, `POST /api/status/bulk` | routes/DashboardPage.tsx | loading; nothing to decide; a decision in flight | `Next jobs to decide`, `dash-queue-row`, `Decide on <title>`, `dash-act-apply`, `dash-act-watch`, `dash-act-pass`, `dash-act-skip`, `dash-undo`, `dash-decide-empty` |
| Follow up panel | Today, right | Applications past the wait with no reply, oldest first, and interviews. Log follow-up sets the next follow-up date. | `GET /api/analytics` (tracker), `POST /api/follow-up` | routes/DashboardPage.tsx | nothing due | `dash-log-follow-up`, `Log a follow-up for <title>`, `dash-open-ad`, `Open the ad for <title>` |
| Pipeline health links | Pipeline section | Open the System map, the run on Runs, or the register. Muted. | – | routes/DashboardPage.tsx | – | `dash-open-map`, `dash-open-runs`, `dash-open-register` |
| Run steps | Last run tile | Scrape, pack, score, import, status, health as steps with their state. | `GET /api/runs` | routes/DashboardPage.tsx | – | `Steps` |
| Status bar | Pipeline section | One segment per status, sized by count. | `GET /api/facets` | routes/DashboardPage.tsx | – | `Jobs by status, <n> in all` |
| Impact | Pipeline section, last | Applications, interviews and reply rate. | `GET /api/analytics` | routes/DashboardPage.tsx | – | `dash-impact` |

## Job register: header, views and filters

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Search | Register header | Free text over title, company, ref and description. Debounced 300 ms into the URL. `/` focuses it. | `GET /api/jobs/v2?q=` | routes/register/RegisterPage.tsx | – | `search` |
| Export CSV | Register header | Downloads the current filter (all pages) as CSV. With rows selected, exports only those. | `GET /api/export.csv`, `POST /api/export.csv` | routes/register/RegisterPage.tsx | error notice on failure | `export-csv` |
| Keyboard shortcuts (?) | Register header | Opens the hotkey overlay. | – | routes/register/RegisterPage.tsx | – | `hotkeys-open`, `Keyboard shortcuts` |
| Views | Below header | One tab per view with its count: Work queue, Shortlist, Live, Passed, Rejected, All. | `GET /api/facets` | routes/register/RegisterPage.tsx | selected view has the selected border (`--selected`) | `Views`, `view-<id>` (`view-queue`, `view-shortlist`, `view-live`, `view-passed`, `view-rejected`, `view-all`) |
| Follow-up | Views line | Amber callout with the number of Applied rows past the No Reply age. Links to Analytics. | `GET /api/analytics` | routes/register/RegisterPage.tsx | hidden when 0 | `follow-up-callout` |
| Saved view | Views line | Applies a saved filter set. | – (localStorage) | routes/register/RegisterPage.tsx | damaged entry shows an error notice | `saved-view` |
| Delete saved view | Next to a saved view | Removes it. | – | routes/register/RegisterPage.tsx | – | `Delete saved view <name>` |
| Save view | Views line, right | Opens a name field to save the current filters. | – | routes/register/RegisterPage.tsx | – | `save-view` |
| Match tier filter | Below the views | Shows one tier, or All. Each segment shows how many rows of the current view and filters are in that tier. Click the selected tier again to clear it. Sort by tier puts Top match first. | `GET /api/jobs/v2?tier=` (`tier_counts`), `?sort=tier` | routes/register/RegisterPage.tsx | the selected segment is filled; Sort by tier is off when the grid is already sorted by tier | `Match tier`, `tier-filter`, `tier-all`, `tier-<tier>`, `tier-count-<tier>`, `sort-by-tier` |
| View name / Save | Save view form | Names and stores the view. Esc cancels. | – | routes/register/RegisterPage.tsx | empty name does nothing | `save-view-name`, `Saved view name`, `save-view-confirm` |
| Board / Category / Lane / JEV | Filter bar | Multi-select filters with counts. | `GET /api/jobs/v2`, `GET /api/facets` | routes/register/RegisterPage.tsx, components/ui/menu.tsx | narrowed filter has the selected border (`--selected`) | `filter-board`, `filter-category`, `filter-lane`, `filter-decision` |
| Check scoring | Filter bar | One scoring flag (near threshold, contradiction, missing gates, ...) with its job count. Shows jobs that carry that flag. The Decide borderline line opens it with near threshold. | `GET /api/jobs/v2?flag=`, `GET /api/facets` (`by_flag`) | routes/register/RegisterPage.tsx, domain/filters.ts | Any flag (default); a flag picked (chip "Check scoring: <flag>") | `filter-flag` |
| Financial services only | Filter bar | Shows rows marked financial services. | `GET /api/jobs/v2?fs=yes` | routes/register/RegisterPage.tsx | – | `filter-fs` |
| ANZSCO at least | Filter bar | Minimum ANZSCO score (/100). | `GET /api/jobs/v2?min_anzsco=` | routes/register/RegisterPage.tsx | – | `filter-anzsco` |
| Columns | Filter bar | Column chooser. Stored in Settings. At least one column stays. | – (localStorage) | routes/register/RegisterPage.tsx | shows "(n of m)" | `column-chooser` |
| Locks on / Unlocked for 1 change | Filter bar, right | Toggles Unlock. When on, your next change (one row, or one bulk move) overwrites locked rows (protected rows, and Pending review moves outside your one-step triage). Then the locks are on again by themselves (one-shot, not sticky). | sends `unlock: "all"` once on `POST /api/status/bulk`, else `unlock: "none"` | routes/register/RegisterPage.tsx, domain/status.ts (`unlockLatch`) | off (default); on (red, danger style) until the next change | `unlock-toggle` |
| Undo | Filter bar, right | Reverts the last decision batch (also `U` or `Ctrl+Z`). Sends `unlock: "all"` because it only puts back rows that you moved; it does not spend or need Unlock. | `POST /api/status/bulk` | routes/register/RegisterPage.tsx, routes/register/useDecisions.ts | disabled when nothing to undo or a request is pending | `undo` |
| Filter chip ✕ | Chip row | Removes one filter. | `GET /api/jobs/v2` | routes/register/RegisterPage.tsx | hidden when no filters | `Active filters`, `filter-chips`, `Remove filter <label>` |
| Clear all | Chip row | Removes every filter. Keeps view, sort and page size. | `GET /api/jobs/v2` | routes/register/RegisterPage.tsx | – | `clear-filters` |

## Job register: grid and pager

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Job register grid | Centre | One page of rows. Arrow keys or J/K move focus; Enter or O opens the drawer. | `GET /api/jobs/v2` | routes/register/Grid.tsx | low-value columns hide while the drawer is open | `Job register`, `register-grid` |
| Select all rows on this page | Grid header | Selects every row on the page. | – | routes/register/Grid.tsx | indeterminate when some are selected | `select-page`, `Select all rows on this page` |
| Column header sort | Grid header | Sorts by that column. Click again to flip the order. | `GET /api/jobs/v2?sort=&order=` | routes/register/Grid.tsx | `aria-sort` on the sorted column | `sort-<column>` |
| Row | Grid | Focus, open or select one job. Shows status (glyph and text), lock badge, scores, JEV, role. | – | routes/register/Grid.tsx | focused; open (`--selected` bar); selected | `register-row` |
| Why (register) | Grid, after Role | The first clause of the JEV reason (full reason in the tooltip and the drawer). Hidden while the drawer is open, because the drawer shows the whole reason. Old saved column settings get it once. | `GET /api/jobs/v2` (`jev_reason`) | routes/register/Grid.tsx, domain/why.ts | "–" when there is no reason | `row-why` |
| Applied date | Row, status cell | The date the row moved to Applied (`applied_at`). Shown on Applied, Interview, Rejected and No reply rows. | `GET /api/jobs/v2` | routes/register/Grid.tsx | hidden before Applied | `row-applied-at` |
| Row checkbox | Row | Selects one row (also `X`). | – | routes/register/Grid.tsx | – | `Select <title>` |
| Status pill and lock badge | Row, drawer | Status as glyph plus text. The lock icon means a protected or Pending review row. A protected row needs Unlock for a status change. A Pending review row takes your triage in one step (Undo puts it back) and still takes scores; JEV and imports cannot move it. | – | components/job/StatusPill.tsx | protected; reviewed | – |
| Match tier chip | Row (Tier column), drawer header | The match tier from the two scores. Top match (green): ANZSCO 224712 score and fit to candidate both above 60. Highlight (gold): either above 60. Review (violet): both above 40. Below (grey): the rest. The tiers are checked in that order, and a missing score is not above any limit. Both scores are on 0–100; fit is the JEV fit level 0–4 times 25. The rule is `matchTier` in src/domain/tier.ts, with the limits `TIER_HIGH` and `TIER_MID`. The API uses the same rule (job_hunter match_tier.py) to filter, sort and count. The tier is not a health check. | `GET /api/jobs/v2` (`tier`), `GET /api/meta` (`tiers`) | components/job/StatusPill.tsx | top; highlight; review; below | `tier-chip` |
| ANZSCO / Fit score | Row, drawer | Number first, then a bar. Drawer shows "/100". | – | components/job/Score.tsx | not scored shows "–" | `<label> <n> out of 100`, `<label>: not scored` |
| Check scoring badge (▲ Check scoring) | Row, JEV column | The last run flagged this job for a person to decide. "Check scoring (n)" means more than one flag. It is a health flag, not the match tier Review. The label names the flags ("Near threshold, review", "FS sources disagree", "Decision contradicts rules"); the tooltip adds the detail. | `GET /api/jobs/v2` (`flags`) | routes/register/Grid.tsx | hidden when the job has no flags | `job-flag-badge`, `Check scoring: <flags>` |
| Empty state | Grid area | "No rows match these filters." | – | routes/register/RegisterPage.tsx | – | `empty` |
| Pager | Grid footer | "Rows a–b of N", sort, rows per page, page n of m. | `GET /api/jobs/v2?limit=&offset=` | routes/register/RegisterPage.tsx | "refreshing" while fetching | `pager`, `row-range` |
| Rows per page | Pager | 25, 50, 100 or 200. | `GET /api/jobs/v2?limit=` | routes/register/RegisterPage.tsx | – | `page-size` |
| ‹ Prev / Next › | Pager | Previous or next page. | `GET /api/jobs/v2?offset=` | routes/register/RegisterPage.tsx | disabled on the first or last page | `page-prev`, `Previous page`, `page-next`, `Next page` |

## Job register: bulk bar

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Bulk bar | Docked above the pager | Shows when rows are selected. | – | routes/register/BulkBar.tsx | hidden with no selection | `bulk-bar`, `Bulk actions` |
| N selected · X locked will be kept | Bulk bar | Predicts how many selected rows the server keeps locked for a normal (non-forward) move. The result notice gives the real count. | – (prediction from `GET /api/meta` rules) | routes/register/BulkBar.tsx | amber when X > 0 | `bulk-summary` |
| Apply / Watch / Pending review / Passed / Skip | Bulk bar, Triage group | Sets that status on every selected row. Protected rows are kept unless Unlock is on. Pending review rows move in one step to Apply, Watch, Passed or Skip (Undo puts them back). One bulk move spends Unlock. | `POST /api/status/bulk` | routes/register/BulkBar.tsx | disabled while pending | `Triage`, `bulk-group-triage`, `bulk-set-<key>` (`bulk-set-a`, `bulk-set-w`, `bulk-set-r`, `bulk-set-p`, `bulk-set-s`) |
| Applied / Interview / Rejected | Bulk bar, Application group (right of Triage, behind a divider) | Sets that status on every selected row. Apply, Watch, Passed, New and Skip rows move to Applied without Unlock; Applied moves to Interview or Rejected without Unlock. Pending review rows move to Applied in one step. Rejected rows are kept unless Unlock is on. | `POST /api/status/bulk` | routes/register/BulkBar.tsx | disabled while pending; amber lock and count when the server will keep rows | `Application`, `bulk-group-application`, `bulk-set-<key>` (`bulk-set-shift-a`, `bulk-set-i`, `bulk-set-shift-r`), `bulk-kept-<key>` (`bulk-kept-shift-a`, `bulk-kept-i`, `bulk-kept-shift-r`) |
| Export CSV (bulk) | Bulk bar | Exports the selected rows. | `POST /api/export.csv` | routes/register/BulkBar.tsx | – | `bulk-export` |
| Clear | Bulk bar | Clears the selection. | – | routes/register/BulkBar.tsx | – | `bulk-clear`, `Clear selection` |

## Job register: evidence drawer

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Drawer | Right of the grid | Job detail for the open row. J/K move to the next row; Esc closes. | `GET /api/job` | routes/register/Drawer.tsx | loading; error with Retry | `drawer` |
| Resize details panel | Drawer left edge | Drag or use arrow keys. Width 360–560 px, stored in Settings. | – | routes/register/Drawer.tsx | – | `drawer-resize`, `Resize details panel` |
| Why JEV said … | Drawer header, under the badges | The full JEV reason for the verdict, so you do not need the Raw JSON tab. | `GET /api/jobs/{base_url}/{ref_id}` (`jev_reason`) | routes/register/Drawer.tsx | hidden when the job has no reason | `drawer-reason` |
| Open job ad | Drawer header, next to Close | Opens the job ad on its board in a new tab (also `Shift+O` in the register). The title and the source id are links to the same ad. Only an http or https link opens. | – | routes/register/Drawer.tsx, domain/triage.ts (`adHref`) | hidden when the job has no web link | `drawer-open-ad`, `drawer-title-link`, `drawer-ref-link` |
| Close details (✕) | Drawer header | Closes the drawer and returns focus to the row. | – | routes/register/Drawer.tsx | – | `drawer-close`, `Close details` |
| Set status buttons (Triage) | Drawer header | Apply A, Watch W, Pending review R, Passed P, Skip S, New N. A lock icon marks a move the server will keep locked. | `POST /api/status/bulk` | routes/register/Drawer.tsx | current status disabled; locked (amber lock icon) | `Set status`, `drawer-group-triage`, `drawer-set-<key>` (`drawer-set-a`, `drawer-set-w`, `drawer-set-r`, `drawer-set-p`, `drawer-set-s`, `drawer-set-n`) |
| Application buttons | Drawer header, under Triage behind a dashed line | Applied Shift+A, Interview I, Rejected Shift+R. Same lock rules as the bulk bar's Application group. | `POST /api/status/bulk` | routes/register/Drawer.tsx | current status disabled; locked (amber lock icon) | `Application`, `drawer-group-application`, `drawer-set-<key>` (`drawer-set-shift-a`, `drawer-set-i`, `drawer-set-shift-r`) |
| Applied date | Drawer header, after the status | "Applied 25 Oct 2026" from `applied_at`. Undo out of Applied clears it; the next Applied stamps a new date. | `GET /api/job` | routes/register/Drawer.tsx | hidden before Applied | `drawer-applied-at` |
| Lock note | Under the status buttons | Says which moves pass and which need Unlock. Pending review: your triage (Apply, Watch, Passed, Skip, Applied) moves in one step and Undo puts it back; New and Interview need Unlock. JEV and imports cannot move it. Passed: "Moves to Applied pass. Locked for other moves: press Unlock." | – | routes/register/Drawer.tsx | hidden when not locked or Unlock is on | `drawer-lock-note` |
| Apply desk panel | Drawer header, under the status buttons | Holds the queue controls of the job. Shown for New, Watch, Apply, Pending Review and In queue jobs. | `GET /api/apply-desk` | routes/register/Drawer.tsx | hidden for other statuses | `drawer-desk` |
| Add to queue | Apply desk panel | Writes the job ad to the apply desk inbox and one queue.csv row, then sets In queue. Does nothing if the job is already queued. | `POST /api/apply-desk/queue` | routes/register/Drawer.tsx | hidden when In queue | `desk-add` |
| Remove from queue | Apply desk panel | Takes the job out before Claude Code starts it. The job returns to its earlier status. | `DELETE /api/apply-desk/queue` | routes/register/Drawer.tsx | shown only while the row state is queued | `desk-remove` |
| Claude Code state | Apply desk panel | The state that Claude Code wrote in queue.csv: queued, grilling, drafted or done. | `GET /api/apply-desk` | routes/register/Drawer.tsx | shown only for In queue | `desk-state` |
| Apply desk files | Apply desk panel | File names that Claude Code wrote to out/ or Old/ (CV, cover letter, note, result.json). Read only. | `GET /api/apply-desk` | routes/register/Drawer.tsx | hidden when no files | `desk-files` |
| Apply desk error | Apply desk panel | The server reason when a queue move is refused. | `POST /api/apply-desk/queue` | routes/register/Drawer.tsx | hidden when no error | `desk-error` |
| Tabs | Drawer | Evidence, Description, History, Apply, Raw. | – | routes/register/Drawer.tsx | – | `Job detail sections`, `tab-evidence`, `tab-description`, `tab-history`, `tab-apply`, `tab-raw` |
| JEV verdict | Evidence tab | Scores and the verdict in words, for example "Reject: 0 of 5 core duties met (needs 2)". | `GET /api/job` | routes/register/Drawer.tsx | no evidence; not scored | `JEV verdict`, `verdict-headline` |
| Check scoring | Evidence tab, above the verdict | Why the last run flagged this job: near threshold (a deciding p within ±0.07 of 0.55), FS sources disagree, or a decision that contradicts the rules. | `GET /api/job` | routes/register/Drawer.tsx | hidden when the job has no flags | `Check scoring`, `drawer-flags` |
| Evidence ladder | Evidence tab | Core duties, context duties and disqualifiers with probabilities, the 0.55 tick and met / not met in words. | `GET /api/job` | components/job/EvidenceLadder.tsx | colour only when a criterion crosses 0.55 | `evidence-ladder`, `<criterion>: <p>, <state>` |
| Focus mode | Description tab | Opens the description full screen (also `F`). | – | routes/register/Drawer.tsx | – | `focus-mode-open` |
| Focus mode dialog | Overlay | Full-screen description with the status buttons. Esc closes. | – | routes/register/Drawer.tsx | – | `focus-mode`, `Focus mode: <title>`, `focus-mode-close` |
| History | History tab | Status changes with time and source. "by JEV", "by you", "by a score import" or "by the system" names who wrote the status (entries from before job_hunter recorded it show none). "(unlocked)" marks a forced move. "(from stamp)" marks history rebuilt from old metadata. | `GET /api/job` | routes/register/Drawer.tsx | "No history yet." | `history-list`, `history-by` |
| Raw | Raw tab | The row's metadata JSON. | `GET /api/job` | routes/register/Drawer.tsx | – | `raw-json` |
| Keyboard shortcuts overlay | Overlay | Lists every hotkey. | – | routes/register/Overlays.tsx | – | `hotkey-overlay`, `Keyboard shortcuts`, `hotkey-overlay-close` |

## Runs

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Run panel | Runs top | The live or selected run. | `GET /api/runs/live` (2 s while live), `GET /api/runs/{run_id}` | routes/RunsPage.tsx | live; ok; failed | `run-panel`, `Run <run_id>` |
| Result line | Run panel, first line | What the run gave you: new jobs, scored of total, and jobs it put in Pending review. "So far" while live, "Stopped" after a failure. | `GET /api/runs` | routes/RunsPage.tsx, domain/runs.ts (`resultLine`) | – | `run-result` |
| Log | Run panel, bottom | The log tail with a source picker, and the full log. | `GET /api/runs/{run_id}/log` | routes/RunsPage.tsx | closed for a finished run; open while live | `run-log-section`, `run-log-toggle`, `run-log`, `log-source` |
| Run state | Run panel | State as glyph plus text. | – | routes/RunsPage.tsx | Queued ○; Scraping, Packing, Scoring ◐; Done ✓; Failed ✕; "(last seen)" suffix and no pulse when the API is down | `run-state` |
| Run steps | Run panel | Ladder: Scrape cards → Pack for scoring → JEV scoring → Done. A score-only run shows "Scrape skipped (score only: New)" in place of the first step. | – | routes/RunsPage.tsx | done; current; failed; pending; skipped | `Run steps`, `run-ladder`, `run-step-skipped` |
| Error box | Run panel | The failed step and the server's error text. A missing key shows a hint to set `TYPESAFE_API_KEY` or `JEV_API_KEY`. An interrupted run (`interrupted: the API or process stopped`, written when the API starts or reads the live run and the run's process is gone) shows a hint to press Resume run. | – | routes/RunsPage.tsx | shown only on failure; interrupted | `run-error`, `run-interrupted` |
| Health | Run panel, under the ladder | The run's health checks in plain words: what failed, the limit, and what to do. Shows only problems until you press Show all. A Done run can carry warnings or a failed check. See docs/OBSERVABILITY.md. | `GET /api/runs/{run_id}/checks` | routes/RunsPage.tsx, components/health.tsx | hidden while live; "The checks run a moment after the run ends." (polls every 5 s for 3 min after the end); "No checks for this run…" for an older run; Run failed ✕ (the run failed, whatever its checks say); Checks passed ●; Warnings ▲; Checks failed ✕ | `Health`, `run-health`, `run-health-badge`, `run-health-summary`, `run-health-all`, `health-list`, `health-item` |
| Resume | Run panel | Restarts a failed run from the failed step. | `POST /api/runs/{run_id}/resume` | routes/RunsPage.tsx | disabled while pending or while a run is live | `run-resume` |
| Cards | Run panel | Per-card scrape results. | – | routes/RunsPage.tsx | – | `Cards` |
| What the run did | Run panel, under the counts | Step timeline from the run's events: each step with its start time, duration and worst level, and every event with its counts in words (found, inserted, duplicates, packed by status, scored, imported). | `GET /api/runs/{run_id}/events` | routes/RunsPage.tsx | loading; "No step events for this run…" for a run from before the run log | `Run timeline`, `run-timeline`, `run-timeline-step`, `run-timeline-empty` |
| Jobs by status, before and after | Run panel | Job counts per status when the run started and when it ended, with the change and a total. | `GET /api/runs` (`status_before`, `status_after`) | routes/RunsPage.tsx | hidden for a run from before the run log | `Jobs by status, before and after`, `run-status-change` |
| Full log | Run panel, under the log tail | Shows or downloads the whole run log: run events plus every card and scorer log, keys hidden. A run from before the run log gets one built from its child logs. | `GET /api/runs/{run_id}/log/full` | routes/RunsPage.tsx | hidden until opened; loading | `run-full-log`, `run-full-log-toggle`, `run-full-log-download`, `run-full-log-text` |
| Log source / log | Run panel | Picks a log stream and shows its tail. | `GET /api/runs/{run_id}/log` | routes/RunsPage.tsx | empty log | `log-source`, `Log source`, `run-log` |
| New run | Runs header | Opens the New run drawer from the right. The page body keeps the latest run, then the history. A started run closes the drawer and the page shows that run. | – | routes/RunsPage.tsx | disabled when the API is down | `run-new` |
| New run drawer | Runs, right side | Holds the Run all form and the Score only form. Esc, the overlay or ✕ closes it. | – | routes/RunsPage.tsx | – | `New run`, `run-new-drawer`, `run-new-close`, `Close new run` |
| Run all form | New run drawer | Card checkboxes, run limits and ▶ Run all. | – | routes/RunsPage.tsx | – | `Run all`, `run-all-form`, `run-cat-<card>` |
| ▶ Run all | New run form | Starts `orchestrator run-all` for the picked cards with jobs per query, cards at once and queries per card. | `POST /api/runs` (202) | routes/RunsPage.tsx | "Starting…" while pending; "A run is live" (disabled) during a run; disabled with no cards or when the API is down | `run-start` |
| Score only | New run drawer, under Run all | Status checkboxes (New, Apply, Watch; New is ticked at first), Max jobs, the count it will pack, and Score only (no scrape). Locked statuses are not offered and the API refuses them. | `GET /api/runs/pack-preview?statuses=New&max_jobs=N` (every 15 s) | components/ScoreOnlyForm.tsx | "Counting…"; "Will pack 3 of 113 New jobs (capped at 3)."; "Nothing to score…"; "Pick at least one status." | `Score only`, `score-only-form`, `score-only-status-<status>`, `score-only-max-jobs`, `score-only-preview` |
| Score only (no scrape) | Score only form | Starts `pipeline.py auto-score --statuses <picked> --max-jobs N`: the same run as Run all without the scrape step. It packs the picked statuses, scores them with JEV, imports and archives the pack. The run shows live in the run panel. | `POST /api/runs` (202) with `mode: "auto-score"`, `statuses`, `max_jobs` | components/ScoreOnlyForm.tsx | "Starting…" while pending; "A run is live" (disabled) during a run; disabled with nothing to pack, no status, or the API down | `score-only-start` |
| Start error | New run form | Server error text, for example 409 when a run is already live. | – | routes/RunsPage.tsx | shown only on error | `run-start-error` |
| Run history | Runs bottom | Last 20 runs with state and health. Click a run id to show it in the panel. The Cards column reads "Score only: New" for a score-only run. | `GET /api/runs?limit=20` | routes/RunsPage.tsx | health: Run failed ✕ (state failed comes first); Not checked ○; Checks passed ●; Warnings ▲; Checks failed ✕ | `Run history`, `run-history`, `run-history-open`, `run-history-health` |

## Add jobs by link (Runs)

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Add jobs by link | Runs, above Run history | Paste one or more job links separated by ";". Each link is fetched, registered and scored with JEV. A line says what happened: scored (Review or Skip), registered and not scored, already known, or why it was not read. | `POST /api/intake` | components/UrlIntakeForm.tsx | idle; fetching; result list; JEV key not set (registered, not scored); error | `intake`, `Add jobs by link`, `Add jobs by link form`, `intake-form` |
| Job links input | Add jobs by link | Text box for the links, separated by ";". | – | components/UrlIntakeForm.tsx | – | `intake-input`, `Job links, separated by ;` |
| Fetch and score | Add jobs by link | Sends the links to the API. Disabled while the box is empty or a request is running. | `POST /api/intake` | components/UrlIntakeForm.tsx | "Fetching…" | `intake-submit`, `Fetch and score` |
| Intake summary | Under the input | Counts the results in words, for example "2 links: 1 scored, 1 already known." | – | components/UrlIntakeForm.tsx | idle text; fetching; counts; JEV key not set | `intake-summary` |
| Intake results | Add jobs by link, below the form | One line per link: the recommendation (or outcome), the status and the reason. | – | components/UrlIntakeForm.tsx | empty until a request | `intake-results`, `intake-item` |
| Intake error | Add jobs by link | Server error text, for example 422 for an empty box. | – | components/UrlIntakeForm.tsx | shown only on error | `intake-error` |

## Scoring & eval

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Scorer preflight | Scoring top | Whether the scorer can start and why not. | `GET /api/scoring` | routes/ScoringPage.tsx | ok; key missing | `Scorer preflight`, `preflight` |
| Evaluation runs | Scoring | Eval pack results table. | `GET /api/scoring` | routes/ScoringPage.tsx | none yet | `Evaluation runs`, `eval-table` |
| Fit CSV import | Scoring | Pick CSV files, Preview (dry run on a DB copy), then Apply import. | `POST /api/import/fit-csv` | routes/ScoringPage.tsx | Preview disabled with no files; Apply disabled until a preview; error text | `Fit CSV import`, `Fit CSV files`, `fit-csv-files`, `fit-csv-preview`, `fit-csv-apply`, `fit-csv-result` |
| Chat JSON import | Scoring | Paste scores JSON, Preview, then Apply import. | `POST /api/import/scores-json` | routes/ScoringPage.tsx | Preview disabled when empty; Apply disabled until a preview | `Chat JSON import`, `Scores JSON`, `scores-json-preview`, `scores-json-apply` |

## Analytics

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| First seen within | Analytics header | Limits counts to jobs first seen in the last N days. | `GET /api/analytics?days=` | routes/AnalyticsPage.tsx | – | `analytics-days`, `First seen within` |
| Pipeline funnel | Analytics | In view, Scored, Accepted, Applied, Interview counts, each with the conversion from the step before (hover for the counts). Interview counts every application that reached an interview, also one rejected later (`interview_at`). | `GET /api/analytics` | routes/AnalyticsPage.tsx, domain/metrics.ts (`funnelSteps`) | "–" when the step before is 0 | `Funnel`, `funnel`, `funnel-<step>` (`funnel-total`, `funnel-scored`, `funnel-accepted`, `funnel-applied`, `funnel-interview`) |
| Register mix | Analytics, under the impact tiles | Ranked bar lists by status, board and lane, with the count and share on every row (rows past 8 fold into Other), and a bar chart of jobs first seen by month. | `GET /api/analytics` | routes/AnalyticsPage.tsx, components/metrics.tsx (`BarList`), domain/metrics.ts (`barRows`) | "No data." | `Register mix`, `By status`, `By board`, `By lane`, `First seen by month`, `mix-status`, `mix-board`, `mix-lane`, `chart-month`, `chart-weekly` |
| Is the search working? | Analytics, under the funnel | Impact tiles: applications in the last 4 weeks against the 4 before, reply rate, interview rate, median days from first seen to your first move, and how often JEV agrees with you (accepts you passed, rejects you kept). A bar chart of applications per week (12 weeks) follows. A metric with nothing to count shows "–". | `GET /api/analytics` (`impact`) | routes/AnalyticsPage.tsx, domain/impact.ts | – | `Impact`, `impact`, `impact-<metric>` (`impact-applied-4w`, `impact-reply-rate`, `impact-interview-rate`, `impact-days-to-decision`, `impact-jev-agreement`) |
| Applications | Analytics | Applied and interview rows with age. | `GET /api/analytics` | routes/AnalyticsPage.tsx | – | `Applications`, `tracker` |
| Next follow-up | Applications table, last column | On an open application (Applied, Interview, No reply): the date of your next follow-up, a short note (saved when you leave the box), and Followed up. Followed up records the time (`followed_up_at`) and sets the next date 7 days on. On an Applied job, a set date decides when the Today Follow up queue counts it; a future date snoozes it. It never changes the status. | `POST /api/follow-up` | routes/AnalyticsPage.tsx, domain/impact.ts (`nextFollowUp`) | "–" on other statuses; "last <date>" after a follow-up | `tracker-follow-up`, `tracker-follow-up-on`, `Next follow-up for <title>`, `tracker-follow-up-note`, `Follow-up note for <title>`, `tracker-followed-up`, `tracker-followed-up-at` |
| Move N overdue to No reply | Applications header | Moves Applied rows past the No Reply age. Reads never do this; only this button and a run do. | `POST /api/maintenance/promote-no-reply` | routes/AnalyticsPage.tsx | disabled when N is 0 or pending | `promote-no-reply` |

## Settings

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Connection | Settings | API base URL. Empty means same origin (the Vite proxy). | `GET /api/health` | routes/SettingsPage.tsx | health line: checking (grey ○); connected; not reachable | `Connection`, `api-base`, `api-base-save`, `settings-health` |
| Display | Settings | Theme (dark or light) and density (compact or comfortable). | – (localStorage) | routes/SettingsPage.tsx | – | `Display`, `theme` and `density` (prefixes), `theme-dark`, `theme-light`, `density-compact`, `density-comfortable` |
| Status meanings | Settings, above Locks | One meaning per status. JEV sets only Skip (score 0, decision reject) and Pending review. Passed is only your pass after a manual review. Rejected is only the employer's rejection. Skip also comes from your Skip action (S). The same text shows as a tooltip on each status chip. | – (domain/status.ts `STATUS_MEANING`) | routes/SettingsPage.tsx | – | `Status meanings`, `status-meanings`, `status-meaning-<status>` (`status-meaning-skip`, `status-meaning-passed`, `status-meaning-rejected`) |
| Locks | Settings | The lock rules from the API, the Pending review rule, the one-shot Unlock rule and the Application rule (what moves to Applied without Unlock). There is no lock option. Pending review is locked against JEV and imports; your triage moves it in one step (`user_forward` in `GET /api/meta`). | `GET /api/meta` | routes/SettingsPage.tsx | – | `Locks`, `review-lock-rule`, `unlock-rule`, `application-rule` |
| Hotkeys | Settings | The hotkey list. | – | routes/SettingsPage.tsx | – | `Hotkeys` |

## JEV history

Data is the `jev_calls` table. See docs/OBSERVABILITY.md. An outcome is accept, borderline, reject or unknown. Borderline means an accept or reject decided by a yes/no question whose p is within 0.07 of the 0.55 threshold. Unknown includes a failed call.

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Run | History header | Picks the run. Opens on the newest run. | `GET /api/jev/runs` | routes/history/HistoryPage.tsx | – | `history-run` |
| Jobs / Canary | History, above the summary | Shows the run's job calls or its canary (golden job) calls. | `GET /api/jev/calls?kind=` | routes/history/HistoryPage.tsx | one is pressed (`aria-checked`) | `Calls`, `history-kind`, `history-kind-ad`, `history-kind-canary` |
| Calls / Batch flow | History, under the header | Two tabs. Calls (the default) is the table below. Batch flow plays the run's batch as an animation (`tab=flow` in the URL). The Run and Jobs / Canary pickers apply to both; the table filters apply only to Calls. | – | routes/history/HistoryPage.tsx, domain/history.ts (`tab`) | one tab is selected (`aria-selected`) | `JEV history views`, `history-tabs`, `history-tab-<tab>`, `history-tab-calls`, `history-tab-flow`, `flow-scope` |
| Rebuilt from run stats | Next to the run time | Shown for older runs whose rows were rebuilt from the run's stats file. | – | routes/history/HistoryPage.tsx | hidden for calls the scorer stored | `history-rebuilt` |
| Show rejects and unknown (<n>) | Right of the toggle | Off by default: the table shows only Accept and Borderline, best fit first. On shows every outcome. An outcome or failed-calls filter shows every row it picks. | – | routes/history/HistoryPage.tsx, domain/history.ts (`hidesRejects`) | off (default); on (`rejects=1` in the URL); disabled while an outcome or error filter is on | `history-show-rejects` |
| <n> of <m> shown | Right of the toggle | How many rows the filters keep. | – | routes/history/HistoryPage.tsx | – | `history-shown` |
| Summary | History, above the table | Decision bar and counts, tier counts (working calls), failed calls, p50 and p95 latency per call. Each count is a filter; press again to clear. | – | routes/history/HistoryPage.tsx | filter on (`aria-pressed`) | `Summary`, `history-summary`, `history-outcome-<outcome>`, `history-outcome-count-<outcome>`, `history-tier-<tier>`, `history-tier-count-<tier>`, `history-errors`, `history-error-count`, `history-latency` |
| JEV calls | History table | One row per ad call: job, Why, decision, ANZSCO, fit, tier, deciding p, latency, error, Check scoring flags. Default sort is fit (best first). Press a sortable header to sort by it; press it again to flip the order (↓ largest first, ↑ smallest first). A missing value is last in either order. A column that is empty on every row (error, flags, latency, deciding p) is hidden. J / K move between rows, Enter or a click opens the call. | – | routes/history/HistoryPage.tsx, domain/history.ts (`sortRows`, `toggleSort`) | no rows match; no stored calls | `JEV calls`, `history-table`, `history-row`, `history-row-outcome`, `history-row-error`, `history-row-flag`, `history-sort-<column>`, `history-no-rows`, `history-empty` |
| Why (history) | History table, after Job | The JEV reason in a few words, then "on roster" or "not on roster" and the fit level. The full reason is in the tooltip. | `GET /api/jev/calls` (`reason`, `fs_roster`, `fit_level`) | routes/history/HistoryPage.tsx, domain/why.ts | "–" when the call has no reason | `history-row-why` |
| History pager | Under the history table | 100 rows a page: "1–100 of N", Previous and Next. A new filter or sort starts on page 1 (`page=` in the URL). | – | routes/history/HistoryPage.tsx, domain/history.ts (`pageOf`, `withPage`) | Previous off on page 1; Next off on the last page | `history-pager`, `history-page-range`, `history-page-prev`, `history-page-next` |
| All calls in this run | Call page header | Back to batch mode with the same filters. | – | routes/history/CallPage.tsx | – | `history-back` |
| Open in register / Move to Pending review | Call page, under the replay bar | Open in register opens the job in the register with the drawer open. Move to Pending review sends a JEV reject back for your review; a locked job stays and the line says so. | `GET /api/job`, `POST /api/status/bulk` | routes/history/CallJobActions.tsx | hidden for canary calls; Move disabled while the job is in Pending review; result line | `call-job-actions`, `call-open-register`, `call-move-review`, `call-job-status`, `call-move-result` |
| Rebuilt / failed call note | Call page, above the diagram | Says the row was rebuilt from run stats, or why the call failed. | – | routes/history/CallPage.tsx | hidden for a normal call | `call-rebuilt`, `call-error` |
| Call diagram | Call page | Input cards (role, source, description length with a cut flag, FS roster) wired into the JEV node (model, deciding p), wired to the outcome rows, ANZSCO, fit to candidate and the tier chip. The winner's wire is thick and flows. Only the winner shows a p: JEV gives one deciding p, not a spread over outcomes. | `GET /api/jev/calls/{id}` | routes/history/JevDiagram.tsx | no flow under reduced motion | `Call diagram`, `jev-diagram`, `JEV call <id>: <outcome>, deciding p <p>`, `input-<card>`, `jev-node`, `deciding-p`, `winner-wire`, `outcome-<outcome>`, `outcome-anzsco`, `outcome-fit`, `outcome-tier` |
| 16 ad questions, latency, tokens and Check scoring | Under the diagram (closed) | Bars for the 16 ad answers with the 0.55 line, latency and tokens (ad + fit), request hash, and this run's Check scoring flags for the job. | – | routes/history/QuestionPanel.tsx | open; closed | `Ad questions`, `question-panel`, `question-row`, `threshold-mark`, `call-flags` |
| This job across runs | Call page bottom | ANZSCO and fit per run as a sparkline, and one row per run with the shift from the run before. Click a row to open that call. | `GET /api/jev/job-calls` | routes/history/JobTimeline.tsx | one point when the job ran once | `This job across runs`, `job-timeline`, `ANZSCO and fit per run`, `timeline-point` |
| Replay | Call page, above the diagram | Steps through the calls of the batch view, one every 2.4 s. Pause holds the call; Stop returns to the call in the URL. | – | routes/history/CallPage.tsx | idle; playing; paused (`data-replay`) | `replay-bar`, `replay-play`, `replay-pause`, `replay-prev`, `Previous call`, `replay-next`, `Next call`, `replay-stop`, `replay-status` |
| No stored calls for this job | `/history/job/<refId>` | Shown when the job has no working ad call. | `GET /api/jev/job-calls` | routes/history/CallPage.tsx | – | `job-no-calls` |
| Open in JEV history → | Runs, under a health check | Opens the run's calls with the filter for that check (for example Canary, Borderline, failed calls). | – | components/health.tsx | shown for checks that map to a filter | `check-history-link` |
| JEV calls (drawer) | Evidence drawer | Opens the job's newest call. | – | routes/register/Drawer.tsx | – | `drawer-jev-history` |
| Batch flow stage | Batch flow tab, top | One particle per job decision of the batch (the ad call of each job attempt; fit rows add no decision). Left: one box per board with its calls and how many were sent. Centre: the JEV hub (decided, in flight). Right: Accept (green), Borderline (amber), Rejected (red) and Unknown (grey, only when the batch has a failed or undecided call), each with a rolling counter. A particle goes board → JEV → its result box, and the counter goes up by one when it lands. The launches are spread in time order, so the last one lands at the end. The counters end on the batch totals. Mapping: `outcomeOf` (as the Calls tab): accept → Accept, reject → Rejected, an accept or reject within 0.07 of the threshold (not `family`) → Borderline, failed call or no decision → Unknown. Particles are on one canvas; under reduced motion: plain dots, no glow or trails, still on the clock. | `GET /api/jev/calls?run_id=&kind=` | routes/history/JevFlow.tsx, domain/jevFlow.ts | idle; playing; paused; done (`data-mode`); reduced (`data-reduced`) | `Batch flow`, `flow`, `flow-stage`, `flow-empty`, `JEV batch: boards, JEV and results`, `flow-board`, `flow-board-count`, `flow-hub`, `flow-result`, `flow-count-<result>`, `flow-canvas` |
| Batch flow controls | Above the stage | Play or pause, restart, the replay speed picker (the same control as the System map: 5 s, 10 s (default) or 20 s of wall-clock time, kept in settings), a scrubber, the time (`4.2 s of 10 s`) and `<n> of <m> decided`. | – | routes/history/JevFlow.tsx, components/SpeedPicker.tsx, components/useReplayClock.ts | playing; paused; done | `flow-transport`, `flow-play`, `Play batch flow`, `flow-pause`, `Pause batch flow`, `flow-restart`, `Restart batch flow`, `flow-speed-picker`, `flow-speed-toggle`, `flow-speed-5s`, `flow-speed-10s`, `flow-speed-20s`, `flow-scrubber`, `Batch flow position`, `flow-clock`, `flow-progress` |
| Decision stream | Batch flow tab, under the stage | Each decision when it lands, newest first (the newest 100): time, board, job, result, fit. Synced with the stage. | – | routes/history/JevFlow.tsx | empty before Play | `Decision stream`, `flow-log`, `flow-log-count`, `flow-log-line` |
| Batch totals | Batch flow tab | Totals of the batch per result with a percentage bar. Always the final totals. | – | routes/history/JevFlow.tsx | – | `Batch totals`, `flow-totals`, `flow-total`, `flow-total-<result>` |
| Score distribution | Batch flow tab | Fit or ANZSCO score in bins of 10, stacked by result. Calls without the score are counted under the chart. | – | routes/history/JevFlow.tsx, domain/jevFlow.ts (`scoreBins`) | Fit (default); ANZSCO | `Score distribution`, `flow-scores`, `Score`, `flow-score-fit`, `flow-score-anzsco`, `flow-scores-missing` |
| Results by board / by lane | Batch flow tab | Accept, Borderline, Rejected and Unknown per board, and per lane. The lane is the job's lane in the register (joined on base_url + ref_id); a job not in the register shows "(not in register)", for example a canary golden job. | `GET /api/jobs/v2?view=all&board=&limit=5000` (lanes) | routes/history/JevFlow.tsx, api/queries.ts (`useJobLanes`) | lanes loading; lanes failed | `flow-panels`, `flow-by-board`, `flow-by-board-row`, `flow-by-lane`, `flow-by-lane-row` |

## System map

Node ids, counts, links and edges live in one typed registry: `domain/systemMap.ts`. A node with a count the API does not give shows "-" and says why in its tooltip.

| Name shown | Where | What it does | Endpoint | Component | States | Id |
|---|---|---|---|---|---|---|
| Pipeline map | System map | The map, the replay controls and the side panel. `data-replay` is `live` (today's counts), `playing`, `paused` or `done` (the replay frame). | see Screens | routes/system-map/SystemMapView.tsx | live; playing; paused; done | `Pipeline map`, `system-map`, `How a job moves through job_hunter`, `map-live` |
| Run picker | Map header, right | Picks the run to replay (`?run=<id>`). Open: the 10 newest runs, each with its start time in Sydney, type (Scrape + score or Score only), status, duration and key count (+N new, or N scored). Typing searches every run by id, status, type or date (26/10, 26 Oct, 2026-10-26, Monday): the server's matches plus the loaded runs that match. Arrow keys move, Enter picks, Esc closes. Rules in domain/runPicker.ts. | `GET /api/runs?limit=20`, `GET /api/runs?q=&limit=50`, `GET /api/runs/{run_id}` | routes/system-map/RunPicker.tsx | closed; open; searching; no match | `run-picker`, `Pick a run to replay`, `run-picker-panel`, `run-picker-input`, `Search runs`, `run-picker-list`, `Runs`, `run-picker-option`, `run-picker-empty` |
| Replay run / Live counts | Map header, right; key R, Esc | Replay run plays the picked run in the replay speed (10 s by default) of wall-clock time: real time maps linearly onto the replay, whatever the run length or event count (a 4 s run and a 1 h run both take 10 s). Lamps change and counts move in proportion. Live counts (Esc) goes back to today's counts. Under reduced motion the replay also plays on the clock, without the pulse and glow; the step buttons walk through it. Rules in domain/replay.ts. | `GET /api/runs/{run_id}/events` | routes/system-map/SystemMapView.tsx | off when there is no run | `map-replay`, `map-replay-stop` |
| Replay controls | Under the map header | Play or pause (Space), restart (R), previous and next step, the replay speed picker (collapsed, it shows the current length, e.g. `Replay 10 s`; open, it offers 5 s, 10 s and 20 s; the pick is kept in settings and a change keeps the replay position), a scrubber, the real-time clock (`00:37:12 of 01:02:00`) and the speed (`1 h 02 m in 10 s (×372)`). An amber "estimated timeline" tag marks a run whose log lacks some times (runs from before run_events or before the replay fields); its tooltip says which times are estimated. | `GET /api/runs/{run_id}/events` | routes/system-map/SystemMapView.tsx, components/SpeedPicker.tsx | live; playing; paused; done; estimated | `map-transport`, `map-play`, `Play replay`, `map-speed-picker`, `map-speed-toggle`, `Replay speed: <n> s. Change`, `Replay speed`, `map-speed-5s`, `map-speed-10s`, `map-speed-20s`, `map-pause`, `Pause replay`, `map-restart`, `Restart replay`, `map-step-prev`, `Previous step`, `map-step-next`, `Next step`, `map-scrubber`, `Replay position`, `map-clock`, `map-speed`, `map-estimated`, `Estimated timeline: <reasons>` |
| Map node | On the map | One stage with its count: live, or the replay's count at that moment. Every node has the same width; the label is at most 14 characters (a long name has a short label, e.g. EFCareer for eFinancialCareers, with the full name in the tooltip and aria-label) and gives way before the count. During a replay `data-lamp` is `queued`, `running`, `done`, `failed` or `skipped`. Click, Enter or Space opens the side panel. | see Screens | routes/system-map/SystemMapView.tsx | hot (replay); lamp (replay); selected; off; failed | `map-node`, `<label>: <count>. <sub>. Open details.`, `map-node-label`, `map-node-count` |
| Node details | Right of the map | What the node is, the owning code, the count, and a link to the filtered Register, Runs or JEV history. Esc or Close shuts it. | – | routes/system-map/SystemMapView.tsx | closed; open | `map-side`, `map-side-close`, `Close details`, `map-side-count`, `map-side-link` |
| Run console | Under the map | The picked run's events on the replay clock. The current replay line is marked; a click jumps there. A line marked est. was rebuilt from the run record (no run_events). | `GET /api/runs/{run_id}/events` | routes/system-map/SystemMapView.tsx | no run; live; replaying | `Run console`, `map-console`, `map-console-line` |

## Run health checks

The check ids that the Health section shows, with the title the UI gives each.
The words are in `src/domain/health.ts`. See `docs/OBSERVABILITY.md`.

| Check id | Title shown | Group |
|---|---|---|
| `run_outcome` | The run finished | Run |
| `pack_scope` | What the run packed | Run |
| `input_boards` | Every board gave cards | Input |
| `input_descriptions` | Descriptions are complete | Input |
| `input_truncated` | Descriptions are not cut off | Input |
| `trace_scored` | Every packed job was scored | Process trace |
| `trace_archive` | Only fully scored packs are archived | Process trace |
| `trace_imported` | Every scored job reached the register | Process trace |
| `jev_errors` | JEV answered without errors | Process trace |
| `drift_accept_rate` | Accept rate is near the baseline | Drift |
| `drift_unknown` | Few jobs without a decision | Drift |
| `drift_fit` | Fit scores match recent runs | Drift |
| `review_near_threshold` | Jobs near the 0.55 line | Check scoring badge |
| `review_fs_disagree` | Financial services sources agree | Check scoring badge |
| `review_contradiction` | Decisions match the rules | Check scoring badge |
| `canary` | Golden jobs score the same | Stability |
| `jev_model` | JEV model did not change | Stability |
| `latency_p95` | JEV latency is normal | Cost (display only) |
| `tokens_per_job` | Tokens per job are normal | Cost (display only) |
| `health_error` | The health checks finished | Checks |
| `one_database` | Scrape and import used one database | Process trace |
| `scores_in_register` | Every JEV score is in the register | Process trace, database |
| `stray_database` | Only one jobs database | Database |
| `run_history_missing` | Every scored run is in this database | Database |

| Flag | Badge text | Meaning |
|---|---|---|
| `near_threshold` | Near threshold, review | A deciding probability is within ±0.07 of 0.55, and a move across 0.55 changes the decision. |
| `fs_disagree` | FS sources disagree | The banks roster says financial services; JEV p is 0.35 or less. |
| `contradiction` | Decision contradicts rules | The stored decision does not agree with the rule, the family or the score. |

## Hotkeys (register)

| Key | What it does |
|---|---|
| J / K | Next / previous row. Moves the drawer too when it is open. |
| Enter or O | Open the drawer. |
| Shift+O | Open the job ad of the open or focused row on its board (new tab). |
| Esc | Close the drawer or an overlay. |
| A W R P S N | Triage: set Apply, Watch, Pending review, Passed, Skip, New on the focused or open row. |
| Shift+A I Shift+R | Application: set Applied, Interview, Rejected on the focused or open row. Shift is part of the key: A is Apply, Shift+A is Applied; R is Pending review, Shift+R is Rejected. Caps Lock without Shift still means A and R. |
| X | Select or clear the focused row. |
| U or Ctrl+Z | Undo the last decision batch. |
| F | Focus mode for the description. |
| / | Focus search. |
| ? | Show the hotkeys. |
