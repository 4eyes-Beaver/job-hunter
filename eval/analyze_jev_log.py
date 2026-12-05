"""Explain a JEV scores CSV without calling a model.

1. Checks whether ANZSCO_224712_SCORE is a fixed function of core_hits, context_hits and exclusions.
2. Counts Pending Review (score > 0) overall and per component.
3. Joins the hand labels and reports the false positive rate.
4. Applies the deterministic parts of the new rule to the log: any exclusion rejects
   (instead of -20), and the bank roster sets is_financial_services.

Usage:
  python eval/analyze_jev_log.py --scores scores.csv --labels eval/jev_top50_labels.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import jev_rubric  # noqa: E402


def implied_score(core: int, context: int, excluded: bool) -> int:
    if core == 0:
        return 0
    return max(0, min(100, 14 * core + 6 * context) - (20 if excluded else 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", required=True)
    ap.add_argument("--labels", required=True)
    args = ap.parse_args()
    rows = list(csv.DictReader(open(args.scores, encoding="utf-8-sig")))
    labels = {j["ref_id"]: j for j in json.load(open(args.labels, encoding="utf-8"))["jobs"]}
    banks = jev_rubric.load_bank_names(Path(__file__).resolve().parents[1] / "database" / "banks_sydney.json")

    exact = sum(1 for r in rows if implied_score(int(r["core_hits"]), int(r["context_hits"]), bool(r["exclusions"]))
                == int(float(r["ANZSCO_224712_SCORE"])))
    pos = [r for r in rows if float(r["ANZSCO_224712_SCORE"]) > 0]
    print(f"rows {len(rows)}; score = min(100, 14*core + 6*context) - 20 if excluded, 0 if core = 0: "
          f"matches {exact}/{len(rows)}")
    print(f"Pending Review (score > 0): {len(pos)}/{len(rows)}")
    print("core_hits among Pending Review:", dict(sorted(Counter(r["core_hits"] for r in pos).items())))
    print("exclusion flag among Pending Review:", dict(Counter(r["exclusions"] or "-" for r in pos)))
    excl_pos = [r for r in pos if r["exclusions"]]
    print(f"new rule, exclusion rejects: Pending Review {len(pos)} -> {len(pos) - len(excl_pos)} "
          f"({len(excl_pos)} excluded jobs no longer pass)")

    lab = [(labels[r["ref_id"]], r) for r in rows if r["ref_id"] in labels]
    t = Counter((l["anzsco_224712"], float(r["ANZSCO_224712_SCORE"]) > 0) for l, r in lab)
    n_neg = sum(v for (k, _), v in t.items() if k == "N")
    print(f"labeled {len(lab)}: Y {sum(v for (k,_),v in t.items() if k=='Y')}, "
          f"B {sum(v for (k,_),v in t.items() if k=='B')}, N {n_neg}")
    print(f"before: false positives {t[('N', True)]}/{n_neg} N jobs go to Pending Review; "
          f"precision {t[('Y', True)]}/{sum(v for (k, p), v in t.items() if p)} (strict), "
          f"{t[('Y', True)] + t[('B', True)]}/{sum(v for (k, p), v in t.items() if p)} (Y+B)")
    lab_excl = sum(1 for l, r in lab if r["exclusions"])
    print(f"labeled jobs with an exclusion flag: {lab_excl}. Exclusion rule alone changes "
          f"{sum(1 for l, r in lab if r['exclusions'] and float(r['ANZSCO_224712_SCORE']) > 0)} labeled outcomes.")
    print("labeled components:", dict(Counter((r["core_hits"], r["context_hits"], r["exclusions"] or "-") for l, r in lab)))
    print("labeled lanes by label:", dict(Counter((l["anzsco_224712"], r["lane"]) for l, r in lab)))
    fs_all = sum(jev_rubric.roster_match(r["company"], banks) for r in rows)
    fs_lab = sum(jev_rubric.roster_match(l["company"], banks) for l, r in lab)
    print(f"roster financial services: {fs_all}/{len(rows)} all rows, {fs_lab}/{len(lab)} labeled rows. "
          f"The rest need the model and stay NULL without it.")


if __name__ == "__main__":
    main()
