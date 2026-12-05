## 1. Score-only run Scoring · Runs page shows Running · its process is gone

Rule broken: After the Runs page polls, it never shows a run as running when the run's process is gone.
In the model, 2 different steps lead into this bug: "the Runs page polls" and "you toggle Unlock" (the state stays the same). The steps below are the shortest path that TLC found.

0. Start: Run no run · Runs page shows nothing · row New
1. You click Score only (no scrape), New picked. Now: Score-only run Packing · Runs page shows nothing · row New
2. The run packs the New row. Now: Score-only run Scoring · Runs page shows nothing · row New · pack waiting
3. The run's process stops (Ctrl+C, a reload, a crash). Now: Score-only run Scoring · Runs page shows nothing · its process is gone
4. The Runs page polls. Now: Score-only run Scoring · Runs page shows Running · its process is gone

With the fix, step 4 (the Runs page polls) takes you to: Score-only run Failed (interrupted) · Runs page shows Run failed · row New · pack waiting.

## 2. Run Scoring · Runs page shows Running · its process is gone

Rule broken: After the Runs page polls, it never shows a run as running when the run's process is gone.
In the model, 2 different steps lead into this bug: "the Runs page polls" and "you toggle Unlock" (the state stays the same). The steps below are the shortest path that TLC found.

0. Start: Run no run · Runs page shows nothing · row New
1. You click Run all. Now: Run Scraping · Runs page shows nothing · row New
2. The scrape adds the row as New. Now: Run Packing · Runs page shows nothing · row New
3. The run packs the New row. Now: Run Scoring · Runs page shows nothing · row New · pack waiting
4. The run's process stops (Ctrl+C, a reload, a crash). Now: Run Scoring · Runs page shows nothing · its process is gone
5. The Runs page polls. Now: Run Scoring · Runs page shows Running · its process is gone

With the fix, step 5 (the Runs page polls) takes you to: Run Failed (interrupted) · Runs page shows Run failed · row New · pack waiting.

## 3. Score-only run Scoring · Runs page shows nothing · row Pending Review 🔒 · pack waiting · a lock changed without Unlock

Rule broken: A locked row never changes without a one-shot Unlock.
Why: the scorer import forces its status over the lock.
In the model, 2 different steps lead into this bug: "the scorer imports the score (sets Pending Review)" and "the scorer imports the score (sets Skip)". The steps below are the shortest path that TLC found.

0. Start: Run no run · Runs page shows nothing · row New
1. You click Score only (no scrape), New picked. Now: Score-only run Packing · Runs page shows nothing · row New
2. You mark the row Passed. Now: Score-only run Packing · Runs page shows nothing · row New
3. The run packs the New row. Now: Score-only run Scoring · Runs page shows nothing · row New · pack waiting
4. The API sets the row Passed. Now: Score-only run Scoring · Runs page shows nothing · row Passed 🔒 · pack waiting
   (1 hidden step: JEV answers for the job)
5. The scorer imports the score (sets Pending Review). Now: Score-only run Scoring · Runs page shows nothing · row Pending Review 🔒 · pack waiting · a lock changed without Unlock

With the fix, step 5 (the scorer imports the score (sets Pending Review)) happens as "the scorer imports the score (sets nothing, row kept)" and keeps you at: Score-only run Scoring · Runs page shows nothing · row Passed 🔒 · pack waiting.

## 4. Score-only run Scoring · Runs page shows nothing · row New · pack waiting · a lock changed without Unlock

Rule broken: A locked row never changes without a one-shot Unlock.
Why: Undo sends Unlock all over a lock set after your move.
In the model, one step leads into this bug: "the API applies your Undo with Unlock all (sets New)". The steps below are the shortest path that TLC found.

0. Start: Run no run · Runs page shows nothing · row New
1. You click Score only (no scrape), New picked. Now: Score-only run Packing · Runs page shows nothing · row New
2. You mark the row Skip. Now: Score-only run Packing · Runs page shows nothing · row New
3. The run packs the New row. Now: Score-only run Scoring · Runs page shows nothing · row New · pack waiting
4. The API sets the row Skip. Now: Score-only run Scoring · Runs page shows nothing · row Skip · pack waiting
5. You press Undo. Now: Score-only run Scoring · Runs page shows nothing · row Skip · pack waiting
   (1 hidden step: JEV answers for the job)
6. The scorer imports the score (sets Pending Review). Now: Score-only run Scoring · Runs page shows nothing · row Pending Review 🔒 · pack waiting
7. The API applies your Undo with Unlock all (sets New). Now: Score-only run Scoring · Runs page shows nothing · row New · pack waiting · a lock changed without Unlock

With the fix, step 6 (the scorer imports the score (sets Pending Review)) happens as "the scorer imports the score (sets nothing, row kept)" and keeps you at: Score-only run Scoring · Runs page shows nothing · row Skip · pack waiting.

## 5. Score-only run Scoring · Runs page shows Running · its process is gone · a lock changed without Unlock

Rule broken: After the Runs page polls, it never shows a run as running when the run's process is gone.
In the model, 2 different steps lead into this bug: "the Runs page polls" and "you toggle Unlock" (the state stays the same). The steps below are the shortest path that TLC found.

0. Start: Run no run · Runs page shows nothing · row New
1. You click Score only (no scrape), New picked. Now: Score-only run Packing · Runs page shows nothing · row New
2. You mark the row Passed. Now: Score-only run Packing · Runs page shows nothing · row New
3. The run packs the New row. Now: Score-only run Scoring · Runs page shows nothing · row New · pack waiting
4. The API sets the row Passed. Now: Score-only run Scoring · Runs page shows nothing · row Passed 🔒 · pack waiting
   (1 hidden step: JEV answers for the job)
5. The scorer imports the score (sets Pending Review). Now: Score-only run Scoring · Runs page shows nothing · row Pending Review 🔒 · pack waiting · a lock changed without Unlock
6. The run's process stops (Ctrl+C, a reload, a crash). Now: Score-only run Scoring · Runs page shows nothing · its process is gone · a lock changed without Unlock
7. The Runs page polls. Now: Score-only run Scoring · Runs page shows Running · its process is gone · a lock changed without Unlock

With the fix, step 5 (the scorer imports the score (sets Pending Review)) happens as "the scorer imports the score (sets nothing, row kept)" and keeps you at: Score-only run Scoring · Runs page shows nothing · row Passed 🔒 · pack waiting.

## 6. Run Scoring · Runs page shows Running · its process is gone · a lock changed without Unlock

Rule broken: After the Runs page polls, it never shows a run as running when the run's process is gone.
In the model, 2 different steps lead into this bug: "the Runs page polls" and "you toggle Unlock" (the state stays the same). The steps below are the shortest path that TLC found.

0. Start: Run no run · Runs page shows nothing · row New
1. You click Run all. Now: Run Scraping · Runs page shows nothing · row New
2. You mark the row Passed. Now: Run Scraping · Runs page shows nothing · row New
3. The scrape adds the row as New. Now: Run Packing · Runs page shows nothing · row New
4. The run packs the New row. Now: Run Scoring · Runs page shows nothing · row New · pack waiting
5. The API sets the row Passed. Now: Run Scoring · Runs page shows nothing · row Passed 🔒 · pack waiting
   (1 hidden step: JEV answers for the job)
6. The scorer imports the score (sets Pending Review). Now: Run Scoring · Runs page shows nothing · row Pending Review 🔒 · pack waiting · a lock changed without Unlock
7. The run's process stops (Ctrl+C, a reload, a crash). Now: Run Scoring · Runs page shows nothing · its process is gone · a lock changed without Unlock
8. The Runs page polls. Now: Run Scoring · Runs page shows Running · its process is gone · a lock changed without Unlock

With the fix, step 6 (the scorer imports the score (sets Pending Review)) happens as "the scorer imports the score (sets nothing, row kept)" and keeps you at: Run Scoring · Runs page shows nothing · row Passed 🔒 · pack waiting.
