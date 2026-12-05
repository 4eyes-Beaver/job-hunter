# JEV scorer evaluation

Hand labels and scripts that measure ANZSCO 224712 false positives. Labels were written by Grok Bot from the ad text. The owner has not reviewed them.

| File | What it holds |
|---|---|
| `jev_top50_labels.json` | Top 50 jobs of the owner's JEV run, sorted by ANZSCO score then fit score. Label `Y` (224712 role), `B` (borderline) or `N` (not 224712), with a one-line reason. |
| `jev_labels.json` | 54 eFinancialCareers jobs from the local DB. Secondary set. Also holds financial services labels. |
| `analyze_jev_log.py` | Reads a JEV scores CSV. Rebuilds the score formula, counts Pending Review, and reports false positives against the labels. No model call. |
| `jev/` | The JEV evaluation of 2026-10-25: stratified sample, labels, run harness, analysis, ablations and raw runs. See `docs/reports/jev-eval-2026-10-25.md`. |

Run the offline analysis:

```bash
python eval/analyze_jev_log.py --scores path/to/scores.csv --labels eval/jev_top50_labels.json
```

Run JEV 3 times on the labeled sample and measure it (needs `TYPESAFE_API_KEY`):

```bash
python eval/jev/run_jev.py --scorer jev_scorer --tag mytry --runs 3
python eval/jev/analyze.py --scorer jev_scorer --tag mytry
```

Owner data (packs, score CSVs) stays out of git under `exports/`.
