## 1. Passed row: Passed, New row: New · 2 changes pending · Unlock on

Rule broken: One Unlock gives one change (owner decision, 25 Oct 2026): Unlock is not sticky.
Why: Unlock stays on after a change, so the next change is unlocked too.
In the model, 3 different steps lead into this bug: "you press P on the New row", "you press W on the New row", and "you click Watch in the bulk bar". The steps below are the shortest path that TLC found.

0. Start: Passed row: Passed, New row: New
1. You turn Unlock on. Now: Passed row: Passed, New row: New · Unlock on
2. You press P on the New row. Now: Passed row: Passed, New row: New · 1 change pending · Unlock on
3. You press P on the New row. Now: Passed row: Passed, New row: New · 2 changes pending · Unlock on

With the fix, step 2 (you press P on the New row) takes you to: Passed row: Passed, New row: New · 1 change pending.

## 2. Passed row: Passed, New row: Passed · New row ticked, bar says 0 kept

Rule broken: With nothing pending, the bulk bar's "locked, will be kept" count is the number the server would keep.
Why: the bulk bar counts locks from a row as it was when you ticked it.
In the model, 4 different steps lead into this bug: "the response arrives and the grid refetches", "you turn Unlock off", "you untick the New row", and "you untick the Passed row". The steps below are the shortest path that TLC found.

0. Start: Passed row: Passed, New row: New
1. You tick the New row. Now: Passed row: Passed, New row: New · New row ticked, bar says 0 kept
2. You press P on the New row. Now: Passed row: Passed, New row: New · 1 change pending · New row ticked, bar says 0 kept
3. The server applies the change. Now: Passed row: Passed, New row: Passed · 1 change pending · New row ticked, bar says 0 kept
4. The response arrives and the grid refetches. Now: Passed row: Passed, New row: Passed · New row ticked, bar says 0 kept

With the fix, step 4 (the response arrives and the grid refetches) takes you to: Passed row: Passed, New row: Passed · New row ticked, bar says 1 kept.
