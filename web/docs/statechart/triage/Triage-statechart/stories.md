## 1. Row: Watch · nothing pending · undo 0 deep · API down

Rule broken: An undo that fails leaves its change on the undo stack, so I can try again.
Why: an undo failed and its change left the undo stack.
In the model, one step leads into this bug: "a request fails". The steps below are the shortest path that TLC found.

0. Start: Row: New · nothing pending · undo 0 deep
1. You press W. Now: Row: New · 1 change pending · undo 0 deep
2. The server moves the row to Watch. Now: Row: Watch · 1 change pending · undo 0 deep
3. The response for the first change arrives. Now: Row: Watch · nothing pending · undo 1 deep
4. You press U. Now: Row: Watch · 1 change pending · undo 0 deep
5. The API goes down. Now: Row: Watch · 1 change pending · undo 0 deep · API down
6. A request fails. Now: Row: Watch · nothing pending · undo 0 deep · API down

With the fix, step 4 (you press U) takes you to: Row: Watch · 1 change pending · undo 1 deep.

## 2. Row: Watch · nothing pending · undo 0 deep

Rule broken: When I have undone every change and nothing is pending, the row is back where it started.
Why: every change was undone, but the row is not back where it started.
In the model, one step leads into this bug: "the undo's response arrives". The steps below are the shortest path that TLC found.

0. Start: Row: New · nothing pending · undo 0 deep
1. You press W. Now: Row: New · 1 change pending · undo 0 deep
2. You press P. Now: Row: New · 2 changes pending · undo 0 deep
3. The server moves the row to Watch. Now: Row: Watch · 2 changes pending · undo 0 deep
4. The server moves the row to Passed. Now: Row: Passed · 2 changes pending · undo 0 deep
5. The response for the first change arrives. Now: Row: Passed · 1 change pending · undo 1 deep
6. You press U. Now: Row: Passed · 2 changes pending · undo 0 deep
7. The server applies an undo to New. Now: Row: New · 2 changes pending · undo 0 deep
8. The response for the second change arrives. Now: Row: New · 1 change pending · undo 1 deep
9. You press U. Now: Row: New · 2 changes pending · undo 0 deep
10. The server applies an undo to Watch. Now: Row: Watch · 2 changes pending · undo 0 deep
11. The undo's response arrives. Now: Row: Watch · 1 change pending · undo 0 deep
12. The undo's response arrives. Now: Row: Watch · nothing pending · undo 0 deep

With the fix, step 3 (the server moves the row to Watch) cannot happen, so you stay at: Row: New · 2 changes pending · undo 0 deep.
