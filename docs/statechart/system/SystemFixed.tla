---------------------------- MODULE SystemFixed ----------------------------
\* The whole system as the code is today: the UI (web/), the API (job_hunter api.py),
\* the pipeline (orchestrator.py + jev_scorer.py) and the store (jobs.sqlite + exports/packs).
\* One run, one job row, one pack with that row in it, one human move and its Undo.
\* Line refs: job_hunter 7aa1eaa (fix/run-failed-health), job-ops-system a9bb52c (fix/run-failed-health).
\* Score only, Resume and the run's process: job_hunter feat/score-only, job-ops-system feat/score-only-ui.
\* This model has no reaper: a run whose process stops stays live (job_hunter main 51904a1,
\* orchestrator.py:204 live_run only hides it). SystemFixed.tla adds the reaper (fix/interrupted-runs).

Locked == {"Passed", "Pending Review"}   \* job_db.py:98 PROTECTED_STATUSES, :105 SEMI_PROTECTED (STATUS_REVIEWED = "Pending Review", :77)
Targets == {"Skip", "Pending Review"}    \* jev_scorer.py import_fit_csvs: score 0 -> Skip (job_db.SCORER_REJECT_STATUS), score > 0 -> Pending Review

NoReq == [to |-> "none", unlock |-> FALSE, undo |-> FALSE, expect |-> "none"]
NoUndo == [from |-> "none", to |-> "none"]

VARIABLES
  apiUp,      \* uvicorn api:app is serving
  apiStopped, \* the API has stopped once (bounds the model)
  uiDown,     \* the UI saw a request fail with status 0 (client.ts:17 isApiDown)
  keyOk,      \* jev_key.load() finds a key (TYPESAFE_KEY_FILE, .env or .ak): jev_key.py:20
  run,        \* pipeline_runs.state: idle, scraping, exporting, scoring, done, failed (orchestrator.py:440-457)
  health,     \* run_health roll-up of a done run: none, ok, fail
  uiRun,      \* what the Runs page shows: none, running, failed, passed (health.ts:65 runHealthLook)
  pack,       \* the run's pack: none, waiting (exports/packs), archived (exports/packs/OLD)
  job,        \* the JEV result for the pack's one job: todo, ok, err
  imported,   \* the scorer imported the pack's CSV into the DB
  status,     \* jobs.status of the row
  unlockOn,   \* the Unlock button (RegisterPage.tsx:62; status.ts:76 one-shot latch)
  req,        \* the status request the UI sent and the API has not answered
  undo,       \* the UI's undo entry (useDecisions.ts:84 pushUndo)
  moved,      \* the human made their one move (bounds the model)
  writer,     \* who wrote jobs.status last: none, api, scorer
  lockBroken, \* a locked row changed through a write that no Unlock allowed
  scoreOnly,  \* the run is Score only (no scrape): options.categories = [] and statuses = New
  owner,      \* the run's process (pipeline_runs.pid): none, alive, gone
  ownerStopped, \* the process has stopped once (bounds the model)
  failedAt,   \* detail.failed_step, where Resume starts (orchestrator.py:604): none or a step
  packedFrom, \* the row's status when the run packed it, or none
  interrupted, \* the run was marked failed because its process was gone
  seenGone    \* a Runs page poll was answered while the run's process was gone

vars == <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
         scoreOnly, owner, ownerStopped, failedAt, packedFrom, interrupted, seenGone>>
runVars == <<scoreOnly, owner, ownerStopped, failedAt, packedFrom, interrupted, seenGone>>

Init ==
  /\ apiUp = TRUE /\ apiStopped = FALSE /\ uiDown = FALSE
  /\ keyOk \in BOOLEAN
  /\ run = "idle" /\ health = "none" /\ uiRun = "none"
  /\ pack = "none" /\ job = "todo" /\ imported = FALSE
  /\ status = "New" /\ unlockOn = FALSE /\ req = NoReq /\ undo = NoUndo /\ moved = FALSE
  /\ writer = "none" /\ lockBroken = FALSE
  /\ scoreOnly = FALSE /\ owner = "none" /\ ownerStopped = FALSE
  /\ failedAt = "none" /\ packedFrom = "none" /\ interrupted = FALSE /\ seenGone = FALSE

\* ---------------- UI (the reader) ----------------
ClickRunAll ==
  /\ run = "idle"
  /\ ~uiDown                                \* RunsPage.tsx:255 Run all is disabled while apiDown
  /\ apiUp                                  \* api.py:1241 start_run answers only when the API is up
  /\ run' = "scraping"                      \* api.py:1215 Popen pipeline.py run-all --db resolve_db_path()
  /\ owner' = "alive" /\ scoreOnly' = FALSE
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 ownerStopped, failedAt, packedFrom, interrupted, seenGone>>

ClickScoreOnly ==                           \* ScoreOnlyForm.tsx:58 Score only (no scrape), statuses New
  /\ run = "idle"
  /\ ~uiDown                                \* ScoreOnlyForm.tsx:58 disabled while blocked (API down)
  /\ apiUp                                  \* api.py:1320 start_run answers only when the API is up
  /\ run' = "exporting"                     \* orchestrator.py:610 no categories: the run skips the scrape
  /\ owner' = "alive" /\ scoreOnly' = TRUE
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 ownerStopped, failedAt, packedFrom, interrupted, seenGone>>

ClickResume ==                              \* RunsPage.tsx:138 Resume run on a failed run
  /\ run = "failed"                         \* RunsPage.tsx:137 only a failed run has Resume run
  /\ apiUp                                  \* api.py:1343 resume_run answers only when the API is up
  /\ run' = failedAt                        \* orchestrator.py:604 resume_at = failed_step
  /\ owner' = "alive"
  /\ job' = IF job = "err" THEN "todo" ELSE job   \* jev_scorer.py scores the waiting pack again
  /\ health' = "none"                       \* orchestrator.py:664 resume clears the old attempt's checks
  /\ failedAt' = "none" /\ interrupted' = FALSE /\ seenGone' = FALSE
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, uiRun, pack, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, ownerStopped, packedFrom>>

ToggleUnlock ==                             \* RegisterPage.tsx:380
  /\ req = NoReq                            \* useDecisions.ts:36 requests run one at a time; the model sends one
  /\ unlockOn' = ~unlockOn
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, job, imported, status, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

Click(to) ==                                \* RegisterPage.tsx:111,479 decide(keys, status, takeUnlock())
  /\ ~moved
  /\ req = NoReq                            \* useDecisions.ts:36 one request at a time
  /\ req' = [to |-> to, unlock |-> unlockOn, undo |-> FALSE, expect |-> "any"]
  /\ unlockOn' = FALSE                      \* status.ts:87 take() spends Unlock
  /\ moved' = TRUE
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, job, imported, status, undo, writer, lockBroken>>
  /\ UNCHANGED runVars

ClickUndo ==
  /\ undo # NoUndo                          \* useDecisions.ts:49 nothing to undo
  /\ req = NoReq                            \* useDecisions.ts:46 the undo waits its turn in the queue
  /\ req' = [to |-> undo.from, unlock |-> FALSE, undo |-> TRUE, expect |-> undo.to]   \* triage.ts undoBatches: unlock "none", expected_status
  /\ undo' = NoUndo
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, job, imported, status, unlockOn, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

\* ---------------- API ----------------
\* POST /api/status/bulk -> JobDB.set_status_bulk (api.py:1013, job_db.py:860), the UI's only write path.
Allowed(r) == r.unlock \/ status = r.to \/ status \notin Locked   \* job_db.py:880 force = unlock == "all"; :180 status_write_allowed
\* A legitimate pass of a lock: an unlocked human change, or an undo of a row that still holds the UI's status.
Legit(r) == (r.unlock /\ ~r.undo) \/ (r.undo /\ status = r.expect)

\* Fix 2: job_db.set_status(expected=) writes a row still in r.expect past its lock; any other row is a conflict.
AllowedFixed(r) == IF r.undo THEN status \in {r.expect, r.to} ELSE Allowed(r)
\* Fix 1: job_db.SCORE_MOVABLE, the only statuses a score import moves without unlock_live.
Movable == {"New", "Apply", "Watch"}

ApiAnswers ==
  /\ req # NoReq
  /\ apiUp                                  \* client.ts:25 the fetch reaches the API
  /\ IF AllowedFixed(req)
       THEN /\ status' = req.to
            /\ writer' = IF status # req.to THEN "api" ELSE writer
            /\ lockBroken' = (lockBroken \/ (status \in Locked /\ status # req.to /\ ~Legit(req)))
            /\ undo' = IF req.undo \/ status = req.to THEN undo ELSE [from |-> status, to |-> req.to]
       ELSE UNCHANGED <<status, writer, lockBroken, undo>>     \* job_db.py:884 kept_locked
  /\ UNCHANGED runVars
  /\ req' = NoReq
  /\ uiDown' = FALSE
  /\ UNCHANGED <<apiUp, apiStopped, keyOk, run, health, uiRun, pack, job, imported, unlockOn, moved>>

RequestFails ==                             \* useDecisions.ts:88 "Status change failed", :66 undo kept
  /\ req # NoReq
  /\ ~apiUp                                 \* client.ts:25 fetch rejects -> ApiError status 0
  /\ req' = NoReq /\ uiDown' = TRUE
  /\ undo' = IF req.undo THEN [from |-> req.to, to |-> req.expect] ELSE undo
  /\ UNCHANGED <<apiUp, apiStopped, keyOk, run, health, uiRun, pack, job, imported, status, unlockOn, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

ApiStops ==
  /\ apiUp
  /\ ~apiStopped
  /\ apiUp' = FALSE /\ apiStopped' = TRUE
  /\ UNCHANGED <<uiDown, keyOk, run, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED runVars
ApiStarts ==
  /\ ~apiUp
  /\ apiUp' = TRUE
  /\ UNCHANGED <<apiStopped, uiDown, keyOk, run, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

Live == {"scraping", "exporting", "scoring"}

Look(r, h) == IF r = "idle" THEN "none"
              ELSE IF r = "failed" THEN "failed"                       \* health.ts:66
              ELSE IF r = "done" THEN (IF h = "ok" THEN "passed" ELSE "failed")
              ELSE "running"

UiPolls ==                                  \* queries.ts useLiveRun and the run list: GET /api/runs, /api/runs/live
  /\ IF apiUp
       THEN IF run \in Live /\ owner = "gone"   \* api.py:1144, :1216 reap_interrupted runs before the answer
              THEN /\ run' = "failed" /\ failedAt' = run /\ interrupted' = TRUE /\ owner' = "none"
                   /\ uiRun' = "failed" /\ uiDown' = FALSE /\ seenGone' = TRUE
              ELSE /\ uiRun' = Look(run, health) /\ uiDown' = FALSE
                   /\ seenGone' = (seenGone \/ owner = "gone")
                   /\ UNCHANGED <<run, failedAt, interrupted, owner>>
       ELSE /\ uiDown' = TRUE /\ UNCHANGED <<uiRun, seenGone, run, failedAt, interrupted, owner>>   \* RunsPage.tsx:211
  /\ (uiRun' # uiRun \/ uiDown' # uiDown \/ seenGone' # seenGone \/ run' # run)
  /\ UNCHANGED <<apiUp, apiStopped, keyOk, health, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED <<scoreOnly, ownerStopped, packedFrom>>

\* Fix 3: orchestrator.py:253 reap_interrupted, called by api.py:1144 GET /api/runs, :1216 GET /api/runs/live
\* and :77 _lifespan when the API starts. It writes a run_outcome fail check.
Reap ==
  /\ apiUp                                  \* api.py:1144, :1216 the poll reaches the API; :77 on start
  /\ run \in Live
  /\ owner = "gone"                        \* orchestrator.py:232 owner_alive: pid gone or heartbeat stale
  /\ run' = "failed" /\ failedAt' = run /\ interrupted' = TRUE /\ owner' = "none"   \* orchestrator.py:245 _mark_interrupted
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, ownerStopped, packedFrom, seenGone>>

\* The run's process stops: Ctrl+C, a reload that sends CTRL_C_EVENT to the group, a crash, or sleep.
\* Model bound, not in the code: it stops once, during scoring, the longest step. The Runs model
\* (web/docs/statechart/runs) lets the process stop in any step.
ProcessStops ==
  /\ run = "scoring"                        \* orchestrator.py:602 the process lives while execute runs the steps
  /\ owner = "alive"
  /\ ~ownerStopped                          \* model bound
  /\ owner' = "gone" /\ ownerStopped' = TRUE
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, failedAt, packedFrom, interrupted, seenGone>>

\* ---------------- Pipeline ----------------
Scrape ==                                   \* orchestrator.py:254 step_scrape: ingest keeps the row New
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scraping"
  /\ run' = "exporting"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

\* orchestrator.py:474 step_export packs options.statuses: New for Score only, else New/Apply/Watch (:48 SCORE_STATUSES)
Picked == IF scoreOnly THEN {"New"} ELSE {"New", "Apply", "Watch"}
Export ==
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "exporting"
  /\ run' = "scoring"
  /\ pack' = IF status \in Picked THEN "waiting" ELSE "none"
  /\ packedFrom' = IF status \in Picked THEN status ELSE "none"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, health, uiRun, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, owner, ownerStopped, failedAt, interrupted, seenGone>>

NoPack ==
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scoring"
  /\ pack = "none"                          \* orchestrator.py:388 nothing pending, the step passes
  /\ run' = "done" /\ health' \in {"ok", "fail"}   \* orchestrator.py:452; run_health.evaluate
  /\ owner' = "none"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, ownerStopped, failedAt, packedFrom, interrupted, seenGone>>

NoKey ==
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scoring"
  /\ pack = "waiting"                       \* orchestrator.py:386 pending
  /\ job = "todo"                           \* orchestrator.py:392 preflight runs before the scorer starts
  /\ ~keyOk                                 \* orchestrator.py:352 jev_key.load() fails -> :394 StepFailed
  /\ run' = "failed"                        \* orchestrator.py:457
  /\ owner' = "none" /\ failedAt' = "scoring"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, ownerStopped, packedFrom, interrupted, seenGone>>

JevAnswers ==                               \* jev_scorer.py:365 score_job
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scoring"                        \* orchestrator.py:400 the scorer runs inside the step
  /\ pack = "waiting"                       \* jev_scorer.py:694 packs in exports/packs
  /\ job = "todo"
  /\ keyOk                                  \* orchestrator.py:392 preflight passed
  /\ job' = "ok"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

JevFails ==                                 \* jev_scorer.py:382 three attempts fail -> row error
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scoring"                        \* orchestrator.py:400
  /\ pack = "waiting"                       \* jev_scorer.py:694
  /\ job = "todo"
  /\ keyOk                                  \* orchestrator.py:392
  /\ job' = "err"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

\* jev_scorer.py:612-618 (and fit_csv.py:64-69 for the Scoring page upload): a live row stays,
\* any other row is written with force = current != target, so Passed and Pending Review are overwritten.
ImportWrites(target) ==
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scoring"                        \* orchestrator.py:400
  /\ pack = "waiting"                       \* jev_scorer.py:694
  /\ job = "ok"                             \* jev_scorer.py:716 a pack with an error is not imported
  /\ ~imported                              \* jev_scorer.py:723 one import per pack
  /\ imported' = TRUE
  \* Fix 1: jev_scorer.py / fit_csv.py keep any status outside Movable unless unlock_live.
  /\ status' = IF status \in Movable THEN target ELSE status
  /\ writer' = IF status \in Movable /\ status # target THEN "scorer" ELSE writer
  /\ UNCHANGED lockBroken
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, pack, job, unlockOn, req, undo, moved>>
  /\ UNCHANGED runVars
ImportScore == \E t \in Targets : ImportWrites(t)

Archive ==                                  \* jev_scorer.py:726-727 archives right after the import
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scoring"                        \* orchestrator.py:400
  /\ pack = "waiting"                       \* jev_scorer.py:700
  /\ imported                               \* jev_scorer.py:724 import_fit_csvs returned
  /\ pack' = "archived"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, run, health, uiRun, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\ UNCHANGED runVars

ScoreEnds ==                                \* orchestrator.py:400 the scorer exits; :407 left = packs not archived
  /\ owner = "alive"                       \* orchestrator.py:602 execute runs every step in the run's process
  /\ run = "scoring"
  /\ pack # "none"                          \* orchestrator.py:388 pending packs
  /\ (job = "err" \/ pack = "archived")     \* jev_scorer.py:716-721 an error leaves the pack; else :727 archived
  /\ IF pack = "archived"
       THEN run' = "done" /\ health' \in {"ok", "fail"}   \* orchestrator.py:452; run_health.evaluate
       ELSE run' = "failed" /\ UNCHANGED health          \* orchestrator.py:418 StepFailed
  /\ owner' = "none"
  /\ failedAt' = IF pack = "archived" THEN "none" ELSE "scoring"
  /\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, ownerStopped, packedFrom, interrupted, seenGone>>

ClickPass == Click("Passed")
ClickSkip == Click("Skip")
ClickApply == Click("Apply")                \* RegisterPage.tsx A key: Apply is packed (orchestrator.py:45) and not locked
Reader == ClickRunAll \/ ClickScoreOnly \/ ClickResume \/ ToggleUnlock \/ ClickPass \/ ClickSkip \/ ClickApply \/ ClickUndo
System == ApiAnswers \/ RequestFails \/ ApiStops \/ ApiStarts \/ UiPolls \/ Scrape \/ Export \/ NoPack
          \/ NoKey \/ JevAnswers \/ JevFails \/ ImportScore \/ Archive \/ ScoreEnds \/ ProcessStops \/ Reap
Next == Reader \/ System
Spec == Init /\ [][Next]_vars

\* ---------------- Rules ----------------
\* The UI never shows a run as passed when the pipeline failed.
NoPassedWhenFailed == uiRun = "passed" => (run = "done" /\ health = "ok")
\* A pack is never archived unless every job in it is scored and imported.
ArchiveOnlyFullyScored == pack = "archived" => (job = "ok" /\ imported)
\* The UI never writes the DB: jobs.status changes only through the API or the scorer.
UINeverWritesDB == writer \in {"none", "api", "scorer"}
\* A locked row never changes without a one-shot Unlock.
LockNeedsUnlock == ~lockBroken
\* A Score only run never scrapes.
ScoreOnlyNeverScrapes == scoreOnly => run # "scraping"
\* A Score only run packs only the statuses you picked (New).
ScoreOnlyPacksPicked == (scoreOnly /\ packedFrom # "none") => packedFrom = "New"
\* After the Runs page polls, it never shows a run as running when the run's process is gone.
NoGhostRun == ~(seenGone /\ uiRun = "running")
=============================================================================
