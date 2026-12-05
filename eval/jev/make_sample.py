"""Draw the stratified JEV eval sample from the owner's 2026-10-24 run.

Strata (cut points on the owner's scores):
  A_high: ANZSCO_224712_SCORE >= 68   A_mid: 20..67   A_low: < 20
  F_high: FIT_SCORE >= 40             F_mid: 15..39.9 F_low: < 15
A_high takes the prior top-50 hand labels on purpose (4 Y, 2 B, 4 top N).
A_mid takes the one title that names process improvement. Fit strata draw
from jobs that no ANZSCO stratum took. Every job also gets a split:
every third job in each stratum (by draw order) goes to the held-out test set.
"""
import csv
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
SEED = 20261025
PER_STRATUM = 9

FORCED = {
    "A_high": [
        "95428580", "4482432595", "7874236da3749361", "4479471821",
        "4481192740", "95460629",
        "826bfe15588a81b3", "4482831397", "4481657465", "24925306",
    ],
    "A_mid": ["4481163436"],
}


def stratum_a(row):
    a = float(row["ANZSCO_224712_SCORE"])
    return "A_high" if a >= 68 else "A_mid" if a >= 20 else "A_low"


def stratum_f(row):
    f = float(row["FIT_SCORE"])
    return "F_high" if f >= 40 else "F_mid" if f >= 15 else "F_low"


def main():
    rows = list(csv.DictReader((DATA / "jev_run_20261024_scores.csv").open(encoding="utf-8")))
    rng = random.Random(SEED)
    taken: dict[str, str] = {}
    order: dict[str, list[str]] = {}
    for name, fn in (("A_high", stratum_a), ("A_mid", stratum_a), ("A_low", stratum_a),
                     ("F_high", stratum_f), ("F_mid", stratum_f), ("F_low", stratum_f)):
        picks = list(FORCED.get(name, []))
        pool = [r["ref_id"] for r in rows if fn(r) == name and r["ref_id"] not in taken and r["ref_id"] not in picks]
        rng.shuffle(pool)
        picks += pool[: max(0, PER_STRATUM - len(picks))]
        for ref in picks:
            taken[ref] = name
        order[name] = picks
    sample = []
    for name, picks in order.items():
        for i, ref in enumerate(picks):
            sample.append({"ref_id": ref, "stratum": name, "split": "test" if i % 3 == 2 else "train"})
    (HERE / "sample.json").write_text(json.dumps(sample, indent=1) + "\n", encoding="utf-8")
    print(f"{len(sample)} jobs, test={sum(s['split'] == 'test' for s in sample)}")


if __name__ == "__main__":
    main()
