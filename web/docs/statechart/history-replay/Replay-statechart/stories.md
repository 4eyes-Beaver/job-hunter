## 1. Playing · call 1 of 0 (not in the batch)

Rule broken: The call on screen is in the batch.
Why: the batch shrank and the index was not pulled back.
In the model, 3 different steps lead into this bug: "the batch changes to 0 calls", "the batch changes to 1 calls", and "the batch changes to 2 calls". The steps below are the shortest path that TLC found.

0. Start: Replay off
1. You press Replay. Now: Playing · call 1 of 2
2. The batch changes to 0 calls. Now: Playing · call 1 of 0 (not in the batch)

With the fix, step 2 (the batch changes to 0 calls) takes you to: Replay off · no calls.

## 2. Paused · call 2 of 2 · moved off call 1

Rule broken: A paused replay keeps the call Pause or a step left on screen.
Why: a tick queued before Pause still moved the call.
In the model, one step leads into this bug: "after 2.4 s, the replay timer fires". The steps below are the shortest path that TLC found.

0. Start: Replay off
1. You press Replay. Now: Playing · call 1 of 2
2. You press Pause. Now: Paused · call 1 of 2
3. After 2.4 s, the replay timer fires. Now: Paused · call 2 of 2 · moved off call 1

With the fix, step 3 (after 2.4 s, the replay timer fires) keeps you at: Paused · call 1 of 2.
