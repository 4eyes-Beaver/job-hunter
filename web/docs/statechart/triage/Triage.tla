---- MODULE Triage ----
\* Register decisions and undo for one row, as feat/control-room-ui does them.
\* UI: web/src/routes/register/RegisterPage.tsx, src/routes/register/useDecisions.ts.
\* API: job_hunter api.py:862 POST /api/status/bulk -> job_db.py:784 set_status_bulk.
\* The row starts New. Locks are in Bulk.tla, so every move here passes.
EXTENDS Naturals, Sequences, FiniteSets

Start == "New"
Targets == {"Watch", "Passed"}   \* triage.ts:27 decisionFor: the W and P hotkeys
MaxDecide == 2                   \* model bound, not in the code

VARIABLES status, reqs, resps, stack, decided, undos, lost, apiUp
vars == <<status, reqs, resps, stack, decided, undos, lost, apiUp>>

Init ==
  /\ status = Start
  /\ reqs = {}
  /\ resps = {}
  /\ stack = <<>>
  /\ decided = 0
  /\ undos = 0
  /\ lost = FALSE
  /\ apiUp = TRUE

Hotkey ==                                          \* RegisterPage.tsx:177-180, no pending check
  /\ decided < MaxDecide
  /\ \E t \in Targets : reqs' = reqs \cup {[id |-> decided, kind |-> "decide", to |-> t, entry |-> ""]}
  /\ decided' = decided + 1
  /\ UNCHANGED <<status, resps, stack, undos, lost, apiUp>>

Undo ==                                            \* RegisterPage.tsx:171, no pending check
  /\ Len(stack) > 0                                \* useDecisions.ts:34-35
  /\ reqs' = reqs \cup {[id |-> 10 + undos, kind |-> "undo", to |-> stack[Len(stack)], entry |-> stack[Len(stack)]]}
  /\ stack' = SubSeq(stack, 1, Len(stack) - 1)     \* useDecisions.ts:39 pops before the request
  /\ undos' = undos + 1
  /\ UNCHANGED <<status, resps, decided, lost, apiUp>>

ServerApplies ==                                   \* api.py:862, job_db.py:800 skips a row already there
  /\ apiUp
  /\ \E q \in reqs :
       /\ status' = q.to
       /\ reqs' = reqs \ {q}
       /\ resps' = resps \cup {[id |-> q.id, kind |-> q.kind, from |-> status, moved |-> status /= q.to]}
  /\ UNCHANGED <<stack, decided, undos, lost, apiUp>>

ResponseArrives ==                                 \* useDecisions.ts:58-60 pushes the undo entry
  /\ \E p \in resps :
       /\ resps' = resps \ {p}
       /\ stack' = IF p.kind = "decide" /\ p.moved THEN Append(stack, p.from) ELSE stack
  /\ UNCHANGED <<status, reqs, decided, undos, lost, apiUp>>

RequestFails ==                                    \* useDecisions.ts:49-50 and :69-70
  /\ ~apiUp
  /\ \E q \in reqs :
       /\ reqs' = reqs \ {q}
       /\ lost' = (lost \/ q.kind = "undo")
  /\ UNCHANGED <<status, resps, stack, decided, undos, apiUp>>

ApiGoesDown ==                                     \* the model lets the API go down once
  /\ apiUp
  /\ apiUp' = FALSE
  /\ UNCHANGED <<status, reqs, resps, stack, decided, undos, lost>>

Next == Hotkey \/ Undo \/ ServerApplies \/ ResponseArrives \/ RequestFails \/ ApiGoesDown

Spec == Init /\ [][Next]_vars

\* When I have undone every change and nothing is pending, the row is back where it started.
UndoAllRestores == (reqs = {} /\ resps = {} /\ stack = <<>> /\ ~lost) => status = Start

\* An undo that fails leaves its change on the undo stack, so I can try again.
FailedUndoKept == ~lost
====
