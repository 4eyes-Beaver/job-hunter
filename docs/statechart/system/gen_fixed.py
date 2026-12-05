s = open("System.tla").read()
def sub(a, b):
    global s
    assert a in s, a
    s = s.replace(a, b)
sub("MODULE System ", "MODULE SystemFixed ")
sub("  /\\ IF Allowed(req)\n", "  /\\ IF AllowedFixed(req)\n")
sub("""  /\\ req' = [to |-> undo.from, unlock |-> TRUE, undo |-> TRUE, expect |-> undo.to]   \\* useDecisions.ts:59 unlock "all\"""",
    """  /\\ req' = [to |-> undo.from, unlock |-> FALSE, undo |-> TRUE, expect |-> undo.to]   \\* triage.ts undoBatches: unlock "none", expected_status""")
sub("ApiAnswers ==\n", """\\* Fix 2: job_db.set_status(expected=) writes a row still in r.expect past its lock; any other row is a conflict.
AllowedFixed(r) == IF r.undo THEN status \\in {r.expect, r.to} ELSE Allowed(r)
\\* Fix 1: job_db.SCORE_MOVABLE, the only statuses a score import moves without unlock_live.
Movable == {"New", "Apply", "Watch"}

ApiAnswers ==
""")
sub("""  /\\ status' = target
  /\\ writer' = IF status # target THEN "scorer" ELSE writer
  /\\ lockBroken' = (lockBroken \\/ (status \\in Locked /\\ status # target))""",
"""  \\* Fix 1: jev_scorer.py / fit_csv.py keep any status outside Movable unless unlock_live.
  /\\ status' = IF status \\in Movable THEN target ELSE status
  /\\ writer' = IF status \\in Movable /\\ status # target THEN "scorer" ELSE writer
  /\\ UNCHANGED lockBroken""")
sub("""\\* The run's process stops:""", """\\* Fix 3: orchestrator.py:253 reap_interrupted, called by api.py:1144 GET /api/runs, :1216 GET /api/runs/live
\\* and :77 _lifespan when the API starts. It writes a run_outcome fail check.
Reap ==
  /\\ apiUp                                  \\* api.py:1144, :1216 the poll reaches the API; :77 on start
  /\\ run \\in Live
  /\\ owner = "gone"                        \\* orchestrator.py:232 owner_alive: pid gone or heartbeat stale
  /\\ run' = "failed" /\\ failedAt' = run /\\ interrupted' = TRUE /\\ owner' = "none"   \\* orchestrator.py:245 _mark_interrupted
  /\\ UNCHANGED <<apiUp, apiStopped, uiDown, keyOk, health, uiRun, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken,
                 scoreOnly, ownerStopped, packedFrom, seenGone>>

\\* The run's process stops:""")
sub("""       THEN /\\ uiRun' = Look(run, health) /\\ uiDown' = FALSE   \\* orchestrator.py:204 the list keeps a run whose process is gone
            /\\ seenGone' = (seenGone \\/ owner = "gone")
       ELSE /\\ uiDown' = TRUE /\\ UNCHANGED <<uiRun, seenGone>>   \\* RunsPage.tsx:211 stale panel, "The API is down"
  /\\ (uiRun' # uiRun \\/ uiDown' # uiDown \\/ seenGone' # seenGone)
  /\\ UNCHANGED <<apiUp, apiStopped, keyOk, run, health, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\\ UNCHANGED <<scoreOnly, owner, ownerStopped, failedAt, packedFrom, interrupted>>""",
"""       THEN IF run \\in Live /\\ owner = "gone"   \\* api.py:1144, :1216 reap_interrupted runs before the answer
              THEN /\\ run' = "failed" /\\ failedAt' = run /\\ interrupted' = TRUE /\\ owner' = "none"
                   /\\ uiRun' = "failed" /\\ uiDown' = FALSE /\\ seenGone' = TRUE
              ELSE /\\ uiRun' = Look(run, health) /\\ uiDown' = FALSE
                   /\\ seenGone' = (seenGone \\/ owner = "gone")
                   /\\ UNCHANGED <<run, failedAt, interrupted, owner>>
       ELSE /\\ uiDown' = TRUE /\\ UNCHANGED <<uiRun, seenGone, run, failedAt, interrupted, owner>>   \\* RunsPage.tsx:211
  /\\ (uiRun' # uiRun \\/ uiDown' # uiDown \\/ seenGone' # seenGone \\/ run' # run)
  /\\ UNCHANGED <<apiUp, apiStopped, keyOk, health, pack, job, imported, status, unlockOn, req, undo, moved, writer, lockBroken>>
  /\\ UNCHANGED <<scoreOnly, ownerStopped, packedFrom>>""")
sub("ScoreEnds \\/ ProcessStops\n", "ScoreEnds \\/ ProcessStops \\/ Reap\n")
open("SystemFixed.tla", "w").write(s)
