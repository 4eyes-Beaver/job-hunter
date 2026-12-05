"""Offline ablation of the jev_scorer gates and thresholds on saved runs. No API call.

  python eval/jev/ablate.py --tag v2 --split train
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import jev_scorer as js  # noqa: E402
from eval.jev.analyze import PACK, load_runs  # noqa: E402


def confusion(runs, labels, jobs, **kw):
    out = []
    for r in runs:
        c = Counter()
        for l in labels:
            d = js.decide(r[l["ref_id"]]["answers"], jobs[l["ref_id"]], **kw)
            c[(l["anzsco_224712"], d["decision"] == "accept")] += 1
        out.append(c)
    tp = sum(c[("Y", True)] for c in out) / len(out)
    fp = sum(c[("N", True)] for c in out) / len(out)
    fn = sum(c[("Y", False)] for c in out) / len(out)
    b = sum(c[("B", True)] for c in out) / len(out)
    return tp, fp, fn, b


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--tag", default="v2")
    p.add_argument("--split", default="train")
    args = p.parse_args()
    labels = [l for l in json.loads((HERE / "labels.json").read_text())["jobs"] if args.split == "all" or l["split"] == args.split]
    jobs = {j["ref_id"]: j for j in json.loads(PACK.read_text())}
    runs = load_runs(args.tag)
    nb = sum(l["anzsco_224712"] == "B" for l in labels)
    print(f"{args.split}: {len(labels)} jobs, Y={sum(l['anzsco_224712']=='Y' for l in labels)} B={nb}. Mean over {len(runs)} runs.")
    print("\nGate ablation (threshold 0.55, min_core 2):")
    for n in range(len(js.GATES) + 1):
        for gates in itertools.combinations(js.GATES, n):
            tp, fp, fn, b = confusion(runs, labels, jobs, gates=gates)
            print(f"  gates={','.join(gates) or 'none':38} TP={tp:.1f} FP={fp:.1f} FN={fn:.1f} B_accept={b:.1f}/{nb}")
    print("\nSingle disqualifier left out (all gates on):")
    for k in js.DISQUALIFIERS:
        tp, fp, fn, b = confusion(runs, labels, jobs, disqualifiers=tuple(x for x in js.DISQUALIFIERS if x != k))
        print(f"  without {k:16} TP={tp:.1f} FP={fp:.1f} FN={fn:.1f} B_accept={b:.1f}/{nb}")
    print("\nThreshold x min_core (all gates on):")
    for thr in (0.45, 0.5, 0.55, 0.6, 0.65, 0.7):
        cells = []
        for mc in (1, 2, 3):
            tp, fp, fn, b = confusion(runs, labels, jobs, threshold=thr, min_core=mc)
            cells.append(f"mc={mc}: TP={tp:.1f} FP={fp:.1f} FN={fn:.1f} B={b:.1f}")
        print(f"  thr={thr:.2f}  " + " | ".join(cells))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
