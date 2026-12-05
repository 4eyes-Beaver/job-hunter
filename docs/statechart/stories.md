## 1. Skip, you had marked Passed

Rule broken: A job you marked Passed, Applied, Interview, or Rejected keeps that status until you change it. Scrape, score import, and reset never change it (README.md "Protect human decisions", app.py:172). The one automatic move is Applied to No Reply after 14 days, and No Reply is then locked too.
Why: a score import that started before you passed the job undid your Passed.
In the model, 4 different steps lead into this bug: "the scorer imports score 0", "the scorer imports score above 0", "you drop the old score CSV (score 0)", and "you drop the old score CSV (score above 0)". The steps below are the shortest path that TLC found.

0. Start: Not in the register
1. The scrape finds the listing. Now: New
2. You click Auto-score. Now: New, scoring in progress
3. You click Passed. Now: Passed, scoring in progress
4. The scorer imports score 0. Now: Skip, you had marked Passed

## 2. Skip, you had marked Pending Review

Rule broken: A job you put in Pending Review stays there until you move it. Scores may land, but automation does not change its status (app.py:173, job_db.py:104).
Why: a score import moved the job out of Pending Review.
In the model, 2 different steps lead into this bug: "the scorer imports score 0" and "you drop the old score CSV (score 0)". The steps below are the shortest path that TLC found.

0. Start: Not in the register
1. The scrape finds the listing. Now: New
2. You click Auto-score. Now: New, scoring in progress
3. You click Pending Review. Now: Pending Review, scoring in progress
4. The scorer imports score 0. Now: Skip, you had marked Pending Review

## 3. Apply, Applied stamp over 14 days old, you had marked Applied

Rule broken: A job you marked Passed, Applied, Interview, or Rejected keeps that status until you change it. Scrape, score import, and reset never change it (README.md "Protect human decisions", app.py:172). The one automatic move is Applied to No Reply after 14 days, and No Reply is then locked too.
Why: a Chat score import with apply-status overwrote a No Reply job.
In the model, 2 different steps lead into this bug: "you import Chat scores with apply-status (Apply)" and "you import Chat scores with apply-status (Skip)". The steps below are the shortest path that TLC found.

0. Start: Not in the register
1. The scrape finds the listing. Now: New
2. You click Applied. Now: Applied, under 14 days
3. 14 days pass. Now: Applied, over 14 days
4. You open Analytics. Now: No Reply after applied
5. You import Chat scores with apply-status (Apply). Now: Apply, Applied stamp over 14 days old, you had marked Applied

## 4. New, Applied stamp over 14 days old, you had marked Applied

Rule broken: A job you marked Passed, Applied, Interview, or Rejected keeps that status until you change it. Scrape, score import, and reset never change it (README.md "Protect human decisions", app.py:172). The one automatic move is Applied to No Reply after 14 days, and No Reply is then locked too.
Why: reset-scores moved a No Reply job back to New.
In the model, one step leads into this bug: "you run reset-scores". The steps below are the shortest path that TLC found.

0. Start: Not in the register
1. The scrape finds the listing. Now: New
2. You click Applied. Now: Applied, under 14 days
3. 14 days pass. Now: Applied, over 14 days
4. You open Analytics. Now: No Reply after applied
5. You run reset-scores. Now: New, Applied stamp over 14 days old, you had marked Applied

## 5. No Reply after applied, you marked Applied under 14 days ago

Rule broken: A job you mark Applied shows Applied for 14 days before it shows No Reply after applied.
Why: the 14 days count from the first Applied stamp, not from your latest Applied.
In the model, one step leads into this bug: "you open Analytics". The steps below are the shortest path that TLC found.

0. Start: Not in the register
1. The scrape finds the listing. Now: New
2. You click Rejected. Now: Rejected, Applied stamp under 14 days old
3. 14 days pass. Now: Rejected, Applied stamp over 14 days old
4. You unlock and set Applied. Now: Applied again, first Applied stamp over 14 days old
5. You open Analytics. Now: No Reply after applied, you marked Applied under 14 days ago

## 6. Skip, Applied stamp over 14 days old, you had marked Applied

Rule broken: A job you marked Passed, Applied, Interview, or Rejected keeps that status until you change it. Scrape, score import, and reset never change it (README.md "Protect human decisions", app.py:172). The one automatic move is Applied to No Reply after 14 days, and No Reply is then locked too.
Why: an old score CSV dropped on the Score page overwrote a No Reply job.
In the model, 3 different steps lead into this bug: "you import Chat scores with apply-status (Skip)", "you drop the old score CSV (score 0)", and "you drop the old score CSV (score above 0)". The steps below are the shortest path that TLC found.

0. Start: Not in the register
1. The scrape finds the listing. Now: New
2. You click Auto-score. Now: New, scoring in progress
3. You click Applied. Now: Applied, under 14 days, scoring in progress
4. The scorer imports score 0. Now: Applied, under 14 days
5. 14 days pass. Now: Applied, over 14 days
6. You open Analytics. Now: No Reply after applied
7. You drop the old score CSV (score 0). Now: Skip, Applied stamp over 14 days old, you had marked Applied
