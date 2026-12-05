---- MODULE Replay ----
\* A first, naive design of the History Replay (the design check before the code; it never shipped).
\* A queued tick moves the call even after Pause, and a batch that shrinks (refetch, filter) keeps the old index.
\* UI: web/src/routes/history/CallPage.tsx (timer), src/domain/history.ts replay().
EXTENDS Integers

MaxSize == 3                      \* model bound: calls in the batch

\* held: the call Pause or a step left on screen; -1 when not paused.
\* queued: a tick timer is set (it can still fire just after Pause).
VARIABLES mode, index, size, queued, held
vars == <<mode, index, size, queued, held>>

Init ==
  /\ mode = "idle" /\ index = 0 /\ size = 2 /\ queued = FALSE /\ held = -1

Play ==
  /\ mode /= "playing" /\ size > 0
  /\ mode' = "playing"
  /\ index' = IF mode = "paused" /\ index < size - 1 THEN index ELSE 0
  /\ queued' = TRUE /\ held' = -1
  /\ UNCHANGED size

Pause ==
  /\ mode = "playing"
  /\ mode' = "paused" /\ held' = index
  /\ UNCHANGED <<index, size, queued>>        \* the queued tick is not cancelled in time

Stop ==
  /\ mode /= "idle"
  /\ mode' = "idle" /\ index' = 0 /\ held' = -1
  /\ UNCHANGED <<size, queued>>

Tick ==                                        \* naive: advances whatever the mode
  /\ queued
  /\ IF index < size - 1
       THEN /\ index' = index + 1 /\ queued' = (mode = "playing") /\ UNCHANGED <<mode, held>>
       ELSE /\ IF mode = "playing" THEN mode' = "paused" /\ held' = index ELSE UNCHANGED <<mode, held>>
            /\ queued' = FALSE /\ UNCHANGED index
  /\ UNCHANGED size

StepNext ==
  /\ size > 0
  /\ mode' = "paused"
  /\ index' = IF mode = "idle" THEN 0 ELSE IF index < size - 1 THEN index + 1 ELSE index
  /\ held' = index'
  /\ UNCHANGED <<size, queued>>

StepBack ==
  /\ size > 0
  /\ mode' = "paused"
  /\ index' = IF mode = "idle" THEN size - 1 ELSE IF index > 0 THEN index - 1 ELSE 0
  /\ held' = index'
  /\ UNCHANGED <<size, queued>>

Refetch ==                                     \* naive: the batch changes size, the index stays
  /\ \E n \in 0..MaxSize :
       /\ n /= size
       /\ size' = n
  /\ UNCHANGED <<mode, index, queued, held>>

Next == Play \/ Pause \/ Stop \/ Tick \/ StepNext \/ StepBack \/ Refetch
Spec == Init /\ [][Next]_vars

\* The call on screen is in the batch.
IndexInRange == mode /= "idle" => index < size
\* A paused replay keeps the call Pause or a step left on screen.
PausedStays == mode = "paused" => index = held
====
