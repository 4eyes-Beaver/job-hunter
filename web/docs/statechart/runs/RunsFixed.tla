---- MODULE RunsFixed ----
\* The fix: start and resume wait for the live poll, the pill stops pulsing on a failed poll,
\* and a live poll that finds no run refetches the run list first.
\* UI: web/src/routes/RunsPage.tsx, src/components/AppShell.tsx (LivePill), src/api/queries.ts.
\* API: job_hunter api.py:1033 POST /api/runs, :1051 resume, :940 GET /api/runs/live, :930 GET /api/runs.
\* server is the newest run's state in the run store. The scorer has no key, so scoring can fail.
\* Score only, the run's process and Resume: job-ops-system feat/score-only-ui, job_hunter feat/score-only.
\* The reaper (job_hunter fix/interrupted-runs): a poll marks a live run whose process is gone as failed.
EXTENDS Naturals

Live == {"scraping", "packing", "scoring"}
MaxStarts == 2                   \* model bound, not in the code

\* liveNewer: the live poll returned after the run list did.
\* pillHonest marks this model for the shared map. It never changes.
\* scoreOnly: the start you clicked last was Score only. alive: the run's process runs. died: it stopped once.
VARIABLES pillHonest, server, apiUp, posting, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer, scoreOnly, alive, died
vars == <<pillHonest, server, apiUp, posting, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer, scoreOnly, alive, died>>
procVars == <<scoreOnly, alive, died>>

\* RunsPage.tsx:183 the panel shows live.data, else the newest run in the list
Shown == IF liveSeen /= "none" THEN liveSeen ELSE listTop
\* RunsPage.tsx:184 apiDown, from the live poll's error
ApiDownShown == liveErr
\* AppShell.tsx LivePill: no pulse after a failed poll
PillPulses == liveSeen /= "none" /\ ~liveErr

Init ==
  /\ pillHonest = TRUE
  /\ server = "none"
  /\ apiUp = TRUE
  /\ posting = FALSE
  /\ resuming = FALSE
  /\ liveSeen = "none"
  /\ liveErr = FALSE
  /\ listTop = "none"
  /\ starts = 0
  /\ doubled = FALSE
  /\ liveNewer = FALSE
  /\ scoreOnly = FALSE
  /\ alive = FALSE                                \* no run, no process
  /\ died = FALSE

ClickRunAll ==
  /\ liveSeen = "none"                             \* RunsPage.tsx:228 isLive
  /\ ~posting                                      \* RunsPage.tsx:228 start.isPending
  /\ ~ApiDownShown                                 \* RunsPage.tsx:228 apiDown
  /\ starts < MaxStarts
  /\ posting' = TRUE
  /\ starts' = starts + 1
  /\ UNCHANGED <<pillHonest, server, apiUp, resuming, liveSeen, liveErr, listTop, doubled, liveNewer>>
  /\ scoreOnly' = FALSE
  /\ UNCHANGED <<alive, died>>

ClickScoreOnly ==                                  \* ScoreOnlyForm.tsx:58, RunsPage.tsx:285 blocked
  /\ liveSeen = "none"                             \* RunsPage.tsx:285 blocked: live
  /\ ~posting                                      \* RunsPage.tsx:285 blocked: starting
  /\ ~ApiDownShown                                 \* RunsPage.tsx:285 blocked: down
  /\ starts < MaxStarts
  /\ posting' = TRUE
  /\ starts' = starts + 1
  /\ UNCHANGED <<pillHonest, server, apiUp, resuming, liveSeen, liveErr, listTop, doubled, liveNewer>>
  /\ scoreOnly' = TRUE
  /\ UNCHANGED <<alive, died>>

StartLands ==                                      \* api.py:996-1000 refuses while a run is live
  /\ posting
  /\ apiUp                                         \* api.py:1033 the server answers
  /\ IF server \in Live THEN doubled' = TRUE /\ server' = server
                        ELSE server' = (IF scoreOnly THEN "packing" ELSE "scraping") /\ doubled' = doubled   \* orchestrator.py:610 score only skips the scrape
  /\ posting' = FALSE                              \* queries.ts useStartRun awaits the live refetch
  /\ liveSeen' = IF server' \in Live THEN server' ELSE "none"
  /\ liveErr' = FALSE
  /\ liveNewer' = TRUE
  /\ UNCHANGED <<pillHonest, apiUp, resuming, listTop, starts>>
  /\ alive' = (server \notin Live \/ alive)       \* api.py:1336 _launch starts the run's process
  /\ UNCHANGED <<scoreOnly, died>>

StartFails ==
  /\ posting
  /\ ~apiUp                                        \* queries.ts:124 the fetch rejects
  /\ posting' = FALSE
  /\ UNCHANGED <<pillHonest, server, apiUp, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer>>
  /\ UNCHANGED procVars

ClickResume ==
  /\ Shown = "failed"                              \* RunsPage.tsx:94 only a failed run has Resume
  /\ liveSeen = "none"                             \* RunsPage.tsx:95 disabled while live
  /\ ~resuming                                     \* RunsPage.tsx:95 resume.isPending
  /\ starts < MaxStarts
  /\ resuming' = TRUE
  /\ starts' = starts + 1
  /\ UNCHANGED <<pillHonest, server, apiUp, posting, liveSeen, liveErr, listTop, doubled, liveNewer>>
  /\ UNCHANGED procVars

ResumeLands ==                                     \* api.py:1051 -> api.py:996-1000
  /\ resuming
  /\ apiUp                                         \* api.py:1051 the server answers
  /\ IF server \in Live THEN doubled' = TRUE /\ server' = server
     ELSE doubled' = doubled /\ server' = IF server = "failed" THEN "scoring" ELSE server
  /\ resuming' = FALSE                             \* queries.ts useResumeRun awaits the live refetch
  /\ liveSeen' = IF server' \in Live THEN server' ELSE "none"
  /\ liveErr' = FALSE
  /\ liveNewer' = TRUE
  /\ UNCHANGED <<pillHonest, apiUp, posting, listTop, starts>>
  /\ alive' = (server \notin Live \/ alive)       \* api.py:1343 resume_run starts the run's process
  /\ UNCHANGED <<scoreOnly, died>>

ResumeFails ==
  /\ resuming
  /\ ~apiUp                                        \* queries.ts:135 the fetch rejects
  /\ resuming' = FALSE
  /\ UNCHANGED <<pillHonest, server, apiUp, posting, liveSeen, liveErr, listTop, starts, doubled, liveNewer>>
  /\ UNCHANGED procVars

RunAdvances ==                                     \* orchestrator.py steps: scrape, pack, score
  /\ alive                                         \* orchestrator.py:602 the run's process runs the steps
  /\ server \in Live
  /\ server' = CASE server = "scraping" -> "packing"
                 [] server = "packing" -> "scoring"
                 [] server = "scoring" -> "failed"
  /\ UNCHANGED <<pillHonest, apiUp, posting, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer>>
  /\ UNCHANGED procVars

ScoringSucceeds ==                                 \* orchestrator.py, when the scorer has a key
  /\ alive                                         \* orchestrator.py:602 the run's process runs the steps
  /\ server = "scoring"
  /\ server' = "done"
  /\ UNCHANGED <<pillHonest, apiUp, posting, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer>>
  /\ UNCHANGED procVars

\* Reaped == the server state after reap_interrupted (orchestrator.py:253), which api.py:1216 /api/runs/live
\* and api.py:1144 /api/runs call before they answer: a live run whose process is gone becomes failed.
Reaped == IF server \in Live /\ ~alive THEN "failed" ELSE server

LivePoll ==                                        \* queries.ts:69-75, every 2 s while live, else 15 s
  /\ IF apiUp
       THEN /\ server' = Reaped
            /\ liveSeen' = IF Reaped \in Live THEN Reaped ELSE "none"
            /\ liveErr' = FALSE
            /\ listTop' = IF Reaped \in Live THEN listTop ELSE Reaped   \* queries.ts useLiveRun refetches the list
       ELSE /\ liveSeen' = liveSeen                \* React Query keeps the last data on an error
            /\ liveErr' = TRUE
            /\ listTop' = listTop
            /\ server' = server
  /\ liveNewer' = TRUE
  /\ UNCHANGED <<pillHonest, apiUp, posting, resuming, starts, doubled>>
  /\ UNCHANGED procVars

ListPoll ==                                        \* queries.ts:78-83, RunsPage.tsx:168-170
  /\ apiUp                                         \* queries.ts:87 a failed list fetch keeps the old list
  /\ server' = Reaped                              \* api.py:1144 GET /api/runs reaps first
  /\ listTop' = Reaped
  /\ liveNewer' = FALSE
  /\ UNCHANGED <<pillHonest, apiUp, posting, resuming, liveSeen, liveErr, starts, doubled>>
  /\ UNCHANGED procVars

ApiGoesDown ==
  /\ apiUp
  /\ apiUp' = FALSE
  /\ UNCHANGED <<pillHonest, server, posting, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer>>
  /\ UNCHANGED procVars

ApiComesBack ==
  /\ ~apiUp
  /\ apiUp' = TRUE
  /\ UNCHANGED <<pillHonest, server, posting, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer>>
  /\ UNCHANGED procVars

\* The run's process stops: Ctrl+C, a reload that sends CTRL_C_EVENT to the group, a crash, or sleep.
ProcessDies ==
  /\ server \in Live                               \* orchestrator.py:602 the process lives while execute runs
  /\ alive
  /\ ~died                                         \* model bound, not in the code
  /\ alive' = FALSE
  /\ died' = TRUE
  /\ UNCHANGED <<pillHonest, server, apiUp, posting, resuming, liveSeen, liveErr, listTop, starts, doubled, liveNewer, scoreOnly>>

Next == ClickRunAll \/ ClickScoreOnly \/ StartLands \/ StartFails \/ ClickResume \/ ResumeLands \/ ResumeFails
     \/ RunAdvances \/ ScoringSucceeds \/ LivePoll \/ ListPoll \/ ApiGoesDown \/ ApiComesBack \/ ProcessDies

Spec == Init /\ [][Next]_vars

\* Run all and Resume never send a start while a run is live.
NoStartWhileLive == ~doubled

\* While the screen says the API is not reachable, nothing pulses as a live run.
NoPulseWhenDown == ApiDownShown => ~PillPulses

\* When the newest poll says no run is live, the run panel does not show a run as still running.
PanelNotStale == (liveNewer /\ liveSeen = "none" /\ ~liveErr) => ~(Shown \in Live)

\* When the run list is current and the run's process is gone, the panel never shows the run as running.
NoGhostRun == (~alive /\ liveSeen = "none" /\ listTop = server) => ~(Shown \in Live)
====
