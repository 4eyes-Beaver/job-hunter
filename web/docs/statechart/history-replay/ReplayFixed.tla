---- MODULE ReplayFixed ----
\* The shipped design: domain/history.ts replay(). A tick does nothing unless playing, and every render
\* sends "resize", which pulls the index back inside the batch (an empty batch goes to idle).
\* The race stays: a tick can still be queued after Pause. The reducer makes it harmless.
\* UI: web/src/routes/history/CallPage.tsx:41-46, src/domain/history.ts replay().
EXTENDS Integers

MaxSize == 3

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
  /\ UNCHANGED <<index, size, queued>>

Stop ==
  /\ mode /= "idle"
  /\ mode' = "idle" /\ index' = 0 /\ held' = -1
  /\ UNCHANGED <<size, queued>>

Tick ==                                        \* history.ts: if (s.mode !== "playing") return s
  /\ queued
  /\ IF mode /= "playing"
       THEN /\ queued' = FALSE /\ UNCHANGED <<mode, index, held>>
       ELSE IF index < size - 1
         THEN /\ index' = index + 1 /\ queued' = TRUE /\ UNCHANGED <<mode, held>>
         ELSE /\ mode' = "paused" /\ held' = index /\ queued' = FALSE /\ UNCHANGED index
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

Refetch ==                                     \* history.ts "resize": clamp, or idle when empty
  /\ \E n \in 0..MaxSize :
       /\ n /= size
       /\ size' = n
       /\ IF n = 0 \/ mode = "idle"
            THEN /\ mode' = "idle" /\ index' = (IF n = 0 THEN 0 ELSE index) /\ held' = -1
            ELSE /\ index' = IF index < n THEN index ELSE n - 1
                 /\ held' = IF mode = "paused" THEN index' ELSE held
                 /\ UNCHANGED mode
  /\ UNCHANGED queued

Next == Play \/ Pause \/ Stop \/ Tick \/ StepNext \/ StepBack \/ Refetch
Spec == Init /\ [][Next]_vars

IndexInRange == mode /= "idle" => index < size
PausedStays == mode = "paused" => index = held
====
