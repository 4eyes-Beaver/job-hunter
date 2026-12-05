---- MODULE BulkFixed ----
\* Bulk status changes, locks, and Unlock, as feat/control-room-ui does them.
\* UI: web/src/routes/register/{RegisterPage.tsx,BulkBar.tsx}, src/domain/status.ts.
\* API: job_hunter api.py:862 POST /api/status/bulk -> job_db.py:784 set_status_bulk.
\* Row "p" starts Passed (protected). Row "n" starts New.
EXTENDS Naturals, FiniteSets

Rows == {"p", "n"}
Start == [x \in Rows |-> IF x = "p" THEN "Passed" ELSE "New"]
Protected == {"Passed"}          \* job_db.py:172 status_blocks_status_write
Targets == {"Watch", "Passed"}   \* triage.ts:27 decisionFor: the W and P hotkeys
MaxReq == 2                      \* model bound, not in the code
None == "none"

\* countsFrom names the copy of a ticked row that the bulk bar counts locks from. It never changes.
\* allSent counts the changes sent with unlock = "all" since you last turned Unlock on.
VARIABLES status, seen, unlockOn, sel, reqs, resps, sent, forced, countsFrom, allSent
vars == <<status, seen, unlockOn, sel, reqs, resps, sent, forced, countsFrom, allSent>>

\* job_db.py:180 status_write_allowed, with force when unlock = "all" (job_db.py:803)
Allowed(from, to, unlock) == from = to \/ unlock = "all" \/ from \notin Protected
KeptIn(rows, to, unlock, st) == {x \in rows : st[x] /= to /\ ~Allowed(st[x], to, unlock)}
Scope == IF unlockOn THEN "all" ELSE "none"       \* status.ts unlockScope; Pending Review locks like Passed
SelRows == {x \in Rows : sel[x] /= None}
Pending == reqs /= {} \/ resps /= {}              \* useDecisions.ts:77 pending

\* The fix: BulkBar counts from the grid's current copy of each ticked row (RegisterPage.tsx selRows)
Predicted == Cardinality(KeptIn(SelRows, "Skip", Scope, seen))

Init ==
  /\ status = Start
  /\ seen = Start
  /\ unlockOn = FALSE
  /\ sel = [x \in Rows |-> None]
  /\ reqs = {}
  /\ resps = {}
  /\ sent = 0
  /\ forced = FALSE
  /\ allSent = 0
  /\ countsFrom = "grid"

ToggleUnlock ==                                    \* RegisterPage.tsx:365
  /\ unlockOn' = ~unlockOn
  /\ allSent' = IF unlockOn THEN allSent ELSE 0
  /\ UNCHANGED <<status, seen, sel, reqs, resps, sent, forced, countsFrom>>

Select ==                                          \* RegisterPage.tsx:412 keeps the row object
  /\ \E x \in Rows : sel' = [sel EXCEPT ![x] = IF sel[x] = None THEN seen[x] ELSE None]
  /\ UNCHANGED <<status, seen, unlockOn, reqs, resps, sent, forced, countsFrom, allSent>>

Hotkey ==                                          \* RegisterPage.tsx:177-180, on the New row
  /\ sent < MaxReq
  /\ \E t \in Targets : reqs' = reqs \cup {[id |-> sent, rows |-> {"n"}, to |-> t, unlock |-> Scope]}
  /\ sent' = sent + 1
  /\ allSent' = allSent + (IF unlockOn THEN 1 ELSE 0)
  /\ unlockOn' = FALSE                              \* status.ts unlockLatch.take: Unlock is one-shot
  /\ UNCHANGED <<status, seen, sel, resps, forced, countsFrom>>

BulkApply ==                                       \* BulkBar.tsx:44 the Watch button
  /\ SelRows /= {}
  /\ ~Pending                                      \* BulkBar.tsx:44 disabled={pending}
  /\ sent < MaxReq
  /\ reqs' = reqs \cup {[id |-> sent, rows |-> SelRows, to |-> "Watch", unlock |-> Scope]}
  /\ sent' = sent + 1
  /\ sel' = [x \in Rows |-> None]                  \* RegisterPage.tsx:438 clears the selection
  /\ allSent' = allSent + (IF unlockOn THEN 1 ELSE 0)
  /\ unlockOn' = FALSE                              \* status.ts unlockLatch.take: Unlock is one-shot
  /\ UNCHANGED <<status, seen, resps, forced, countsFrom>>

ServerApplies ==                                   \* api.py:862 -> job_db.py:784
  /\ \E q \in reqs :
       LET moved == {x \in q.rows : status[x] /= q.to /\ Allowed(status[x], q.to, q.unlock)}
       IN /\ status' = [x \in Rows |-> IF x \in moved THEN q.to ELSE status[x]]
          /\ forced' = (forced \/ \E x \in moved : status[x] \in Protected /\ q.unlock /= "all")
          /\ reqs' = reqs \ {q}
          /\ resps' = resps \cup {q.id}
  /\ UNCHANGED <<seen, unlockOn, sel, sent, countsFrom, allSent>>

ResponseArrives ==                                 \* queries.ts useBulkStatus onSettled refetches the grid
  /\ \E p \in resps : resps' = resps \ {p}
  /\ seen' = status
  /\ UNCHANGED <<status, unlockOn, sel, reqs, sent, forced, countsFrom, allSent>>

Next == ToggleUnlock \/ Select \/ Hotkey \/ BulkApply \/ ServerApplies \/ ResponseArrives

Spec == Init /\ [][Next]_vars

\* A protected row moves only when Unlock is on.
LocksHold == ~forced

\* With nothing pending, the bulk bar's "locked, will be kept" count is the number the server would keep.
BulkCountTrue == (~Pending /\ SelRows /= {}) => Predicted = Cardinality(KeptIn(SelRows, "Skip", Scope, status))
\* One Unlock gives one change (owner decision, 25 Oct 2026): Unlock is not sticky.
UnlockOneShot == allSent <= 1
====
