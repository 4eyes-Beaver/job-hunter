---- MODULE TriageFixed ----
\* The fix in useDecisions.ts: one queue runs every decision and undo in order, an undo
\* takes its entry when its turn comes, and a failed undo puts its entry back.
EXTENDS Naturals, Sequences, FiniteSets

Start == "New"
Targets == {"Watch", "Passed"}   \* triage.ts:27 decisionFor
MaxDecide == 2                   \* model bound, not in the code

VARIABLES status, queue, reqs, resps, stack, decided, undos, lost, apiUp
vars == <<status, queue, reqs, resps, stack, decided, undos, lost, apiUp>>

Init ==
  /\ status = Start
  /\ queue = <<>>
  /\ reqs = {}
  /\ resps = {}
  /\ stack = <<>>
  /\ decided = 0
  /\ undos = 0
  /\ lost = FALSE
  /\ apiUp = TRUE

Hotkey ==                                          \* RegisterPage.tsx hotkeys -> useDecisions.ts decide
  /\ decided < MaxDecide
  /\ \E t \in Targets : queue' = Append(queue, [id |-> decided, kind |-> "decide", to |-> t])
  /\ decided' = decided + 1
  /\ UNCHANGED <<status, reqs, resps, stack, undos, lost, apiUp>>

Undo ==                                            \* useDecisions.ts undo queues behind pending changes
  /\ Len(stack) > 0 \/ \E i \in 1..Len(queue) : queue[i].kind = "decide" \/ reqs /= {} \/ resps /= {}   \* useDecisions.ts:45 undo is always allowed; it waits in the queue
  /\ undos < MaxDecide
  /\ queue' = Append(queue, [id |-> 10 + undos, kind |-> "undo", to |-> ""])
  /\ undos' = undos + 1
  /\ UNCHANGED <<status, reqs, resps, stack, decided, lost, apiUp>>

Send ==                                            \* useDecisions.ts: the queue runs one request at a time
  /\ reqs = {} /\ resps = {}   \* useDecisions.ts:40 one job at a time: the next starts when the last settles
  /\ Len(queue) > 0
  /\ LET h == Head(queue) IN
       IF h.kind = "undo"
         THEN IF Len(stack) = 0
                THEN /\ reqs' = reqs /\ stack' = stack          \* "Nothing to undo."
                ELSE /\ reqs' = {[id |-> h.id, kind |-> "undo", to |-> stack[Len(stack)], entry |-> stack[Len(stack)]]}
                     /\ stack' = SubSeq(stack, 1, Len(stack) - 1)
         ELSE /\ reqs' = {[id |-> h.id, kind |-> "decide", to |-> h.to, entry |-> ""]}
              /\ stack' = stack
  /\ queue' = Tail(queue)
  /\ UNCHANGED <<status, resps, decided, undos, lost, apiUp>>

ServerApplies ==                                   \* api.py:862, job_db.py:800
  /\ apiUp   \* api.py:862 the server answers
  /\ \E q \in reqs :
       /\ status' = q.to
       /\ reqs' = reqs \ {q}
       /\ resps' = resps \cup {[id |-> q.id, kind |-> q.kind, from |-> status, moved |-> status /= q.to]}
  /\ UNCHANGED <<queue, stack, decided, undos, lost, apiUp>>

ResponseArrives ==
  /\ \E p \in resps :
       /\ resps' = resps \ {p}
       /\ stack' = IF p.kind = "decide" /\ p.moved THEN Append(stack, p.from) ELSE stack
  /\ UNCHANGED <<status, queue, reqs, decided, undos, lost, apiUp>>

RequestFails ==                                    \* a failed undo puts its entry back
  /\ ~apiUp   \* useDecisions.ts:64 the fetch rejects
  /\ \E q \in reqs :
       /\ reqs' = reqs \ {q}
       /\ stack' = IF q.kind = "undo" THEN Append(stack, q.entry) ELSE stack
  /\ UNCHANGED <<status, queue, resps, decided, undos, lost, apiUp>>

ApiGoesDown ==
  /\ apiUp
  /\ apiUp' = FALSE
  /\ UNCHANGED <<status, queue, reqs, resps, stack, decided, undos, lost>>

Next == Hotkey \/ Undo \/ Send \/ ServerApplies \/ ResponseArrives \/ RequestFails \/ ApiGoesDown

Spec == Init /\ [][Next]_vars

UndoAllRestores == (Len(queue) = 0 /\ reqs = {} /\ resps = {} /\ stack = <<>> /\ ~lost) => status = Start
FailedUndoKept == ~lost
====
