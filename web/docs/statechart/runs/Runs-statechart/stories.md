## 1. Panel: Scraping · its process is gone

Rule broken: When the run list is current and the run's process is gone, the panel never shows the run as running.
Why: nothing marks a run failed when its process stops; the list keeps it live.
In the model, 3 different steps lead into this bug: "the run list refetches", "after 2 s, the live poll returns", and "the run's process stops (Ctrl+C, a reload, a crash)". The steps below are the shortest path that TLC found.

0. Start: Panel: no run
1. You click Run all. Now: Panel: no run · Starting…
2. The start request returns. Now: Panel: no run · server: Scraping
3. The run list refetches. Now: Panel: Scraping
4. The run's process stops (Ctrl+C, a reload, a crash). Now: Panel: Scraping · its process is gone

With the fix, step 2 (the start request returns) takes you to: Panel: Scraping · pill pulses.

## 2. Panel: no run · server: Scraping · second start refused (409)

Rule broken: Run all and Resume never send a start while a run is live.
Why: Run all came back on after the start returned and before the live poll saw the run.
In the model, one step leads into this bug: "the start request returns". The steps below are the shortest path that TLC found.

0. Start: Panel: no run
1. You click Run all. Now: Panel: no run · Starting…
2. The start request returns. Now: Panel: no run · server: Scraping
3. You click Run all. Now: Panel: no run · Starting… · server: Scraping
4. The start request returns. Now: Panel: no run · server: Scraping · second start refused (409)

With the fix, step 2 (the start request returns) takes you to: Panel: Scraping · pill pulses.

## 3. Panel: Scraping · pill pulses · screen says API not reachable

Rule broken: While the screen says the API is not reachable, nothing pulses as a live run.
Why: the pill keeps the last live data and pulses after the poll fails.
In the model, one step leads into this bug: "after 2 s, the live poll fails". The steps below are the shortest path that TLC found.

0. Start: Panel: no run
1. You click Run all. Now: Panel: no run · Starting…
2. The start request returns. Now: Panel: no run · server: Scraping
3. After 15 s, the live poll returns. Now: Panel: Scraping · pill pulses
4. The API goes down. Now: Panel: Scraping · pill pulses · API down, not noticed yet
5. After 2 s, the live poll fails. Now: Panel: Scraping · pill pulses · screen says API not reachable

With the fix, step 2 (the start request returns) takes you to: Panel: Scraping · pill pulses.

## 4. Panel: Scraping · its process is gone

Rule broken: When the newest poll says no run is live, the run panel does not show a run as still running.
Why: the live poll hides a run whose process is gone, and the list keeps it live.
In the model, 2 different steps lead into this bug: "after 2 s, the live poll returns" and "after 15 s, the live poll returns". The steps below are the shortest path that TLC found.

0. Start: Panel: no run
1. You click Run all. Now: Panel: no run · Starting…
2. The start request returns. Now: Panel: no run · server: Scraping
3. The run list refetches. Now: Panel: Scraping
4. The run's process stops (Ctrl+C, a reload, a crash). Now: Panel: Scraping · its process is gone
5. After 15 s, the live poll returns. Now: Panel: Scraping · its process is gone

With the fix, step 2 (the start request returns) takes you to: Panel: Scraping · pill pulses.

## 5. Panel: Packing · server: Failed

Rule broken: When the newest poll says no run is live, the run panel does not show a run as still running.
Why: the live poll and the run list refetch at different times.
In the model, 2 different steps lead into this bug: "after 2 s, the live poll returns" and "after 15 s, the live poll returns". The steps below are the shortest path that TLC found.

0. Start: Panel: no run
1. You click Score only (no scrape). Now: Panel: no run · Starting… (score only)
2. The start returns; the run skips the scrape. Now: Panel: no run · server: Packing
3. The run list refetches. Now: Panel: Packing
   (1 hidden step: the run moves to its next step)
4. Scoring fails (no scorer key). Now: Panel: Packing · server: Failed
5. After 15 s, the live poll returns. Now: Panel: Packing · server: Failed

With the fix, step 2 (the start returns; the run skips the scrape) takes you to: Panel: Packing · pill pulses.
