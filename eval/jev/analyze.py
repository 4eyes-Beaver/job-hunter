"""Score saved JEV runs against the labels. Makes no API call.

  python eval/jev/analyze.py --scorer eval.jev.baseline_scorer --tag baseline

Reports, per split (train, test):
  stability: per-question flip rate, noul SD, score SD, decision changes across runs
  accuracy:  TP, FP, FN, precision, recall (label Y is positive, N is negative, B is reported apart)
  fit:       Spearman rank correlation of mean fit with band H>M>L, band agreement
  financial services: accuracy on jobs with a true/false label
  cost:      latency, calls and input tokens per job
"""
from __future__ import annotations

import argparse
import gzip
import importlib
import json
import statistics as st
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
PACK = ROOT / "eval" / "data" / "jev_run_20261024_pack.json"
BAND = {"H": 2, "M": 1, "L": 0}


def load_runs(tag: str) -> list[dict[str, dict]]:
    runs = []
    for path in sorted((HERE / "runs" / tag).glob("run*.jsonl.gz")):
        text = gzip.decompress(path.read_bytes()).decode("utf-8")
        runs.append({r["ref_id"]: r for r in map(json.loads, text.splitlines())})
    return runs


def spearman(x: list[float], y: list[float]) -> float:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(x), ranks(y)
    mx, my = st.mean(rx), st.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else 0.0


def _clean(d: dict) -> dict:
    return {**d, "fit": d["fit"] or 0.0, "anzsco": d["anzsco"] or 0}


def fit_band(fit: float, cuts: tuple[float, float]) -> str:
    return "H" if fit >= cuts[1] else "M" if fit >= cuts[0] else "L"


def analyze(mod, tag: str, labels: list[dict], jobs: dict, cuts, threshold=None, quiet=False) -> dict:
    runs = load_runs(tag)
    kw = {} if threshold is None else {"threshold": threshold}
    out = {}
    for split in ("train", "test", "all"):
        lab = [l for l in labels if split == "all" or l["split"] == split]
        per_run = [{l["ref_id"]: _clean(mod.decide(r[l["ref_id"]]["answers"], jobs[l["ref_id"]], **kw)) for l in lab} for r in runs]
        noul_keys = sorted({k for l in lab for k, a in runs[0][l["ref_id"]]["answers"].items() if a["type"] == "noul"})
        thr = threshold if threshold is not None else getattr(mod, "NOUL_YES", 0.5)
        flips = sds = 0
        nq = 0
        for l in lab:
            for k in noul_keys:
                if k not in runs[0][l["ref_id"]]["answers"]:
                    continue
                vals = [r[l["ref_id"]]["answers"][k]["noul"] for r in runs]
                flips += len({v >= thr for v in vals}) > 1
                sds += st.pstdev(vals)
                nq += 1
        decision_changes = sum(len({p[l["ref_id"]]["decision"] for p in per_run}) > 1 for l in lab)
        fit_sd = [st.pstdev([p[l["ref_id"]]["fit"] for p in per_run]) for l in lab]
        anz_sd = [st.pstdev([p[l["ref_id"]]["anzsco"] for p in per_run]) for l in lab]
        conf = []
        for p in per_run:
            c = Counter()
            for l in lab:
                acc = p[l["ref_id"]]["decision"] == "accept"
                c[(l["anzsco_224712"], acc)] += 1
            tp, fp, fn = c[("Y", True)], c[("N", True)], c[("Y", False)]
            conf.append({"TP": tp, "FP": fp, "FN": fn, "TN": c[("N", False)], "B_accept": c[("B", True)],
                         "B_total": c[("B", True)] + c[("B", False)],
                         "precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn) if tp + fn else None})
        mean_fit = [st.mean(p[l["ref_id"]]["fit"] for p in per_run) for l in lab]
        bands = [BAND[l["fit_band"]] for l in lab]
        band_agree = sum(fit_band(f, cuts) == l["fit_band"] for f, l in zip(mean_fit, lab)) / len(lab)
        fs_lab = [l for l in lab if l["financial_services"] is not None]
        fs_acc = None
        if any(p[l["ref_id"]]["fs"] is not None for p in per_run for l in lab):
            hits = [p[l["ref_id"]]["fs"] == l["financial_services"] for p in per_run for l in fs_lab]
            fs_acc = sum(hits) / len(hits) if hits else None
        rows = [r[l["ref_id"]] for r in runs for l in lab]
        out[split] = {
            "jobs": len(lab), "runs": len(runs), "noul_questions": len(noul_keys),
            "flip_rate": flips / nq if nq else 0.0, "noul_sd_mean": sds / nq if nq else 0.0,
            "decision_changes": decision_changes,
            "fit_sd_mean": st.mean(fit_sd), "fit_sd_max": max(fit_sd),
            "anzsco_sd_mean": st.mean(anz_sd), "anzsco_sd_max": max(anz_sd),
            "per_run": conf,
            "fit_spearman": spearman(mean_fit, bands), "fit_band_agreement": band_agree,
            "fs_accuracy": fs_acc, "fs_labeled": len(fs_lab),
            "latency_median_s": st.median(r["latency_s"] for r in rows if r.get("calls", 1)),
            "latency_p95_s": sorted(r["latency_s"] for r in rows)[int(0.95 * (len(rows) - 1))],
            "input_tokens_per_job": st.mean(r["usage"]["input_tokens"] for r in rows),
            "calls_per_job": st.mean(r.get("calls", 1) for r in rows),
        }
    return out


def drill(mod, tag, labels, jobs, threshold=None):
    """Yes rate of each noul question by label, from run 1, and the accepted N jobs."""
    runs = load_runs(tag)
    kw = {} if threshold is None else {"threshold": threshold}
    thr = threshold if threshold is not None else getattr(mod, "NOUL_YES", 0.5)
    keys = list(dict.fromkeys(k for l in labels for k, a in runs[0][l["ref_id"]]["answers"].items() if a["type"] == "noul"))
    print("\nYes rate per noul question (all runs), by label:")
    print(f"{'question':28} {'Y':>6} {'B':>6} {'N':>6}")
    for k in keys:
        rate = {}
        for lab in "YBN":
            vals = [r[l["ref_id"]]["answers"][k]["noul"] >= thr for r in runs for l in labels
                    if l["anzsco_224712"] == lab and k in r[l["ref_id"]]["answers"]]
            rate[lab] = sum(vals) / len(vals) if vals else 0
        print(f"{k:28} {rate['Y']:6.2f} {rate['B']:6.2f} {rate['N']:6.2f}")
    print("\nFalse positives (label N, accepted in run 1) and misses (label Y, rejected in run 1):")
    for l in labels:
        d = mod.decide(runs[0][l["ref_id"]]["answers"], jobs[l["ref_id"]], **kw)
        if (l["anzsco_224712"] == "N" and d["decision"] == "accept") or (l["anzsco_224712"] == "Y" and d["decision"] != "accept"):
            ans = runs[0][l["ref_id"]]["answers"]
            yes = [k for k in keys if k in ans and ans[k]["noul"] >= thr] + [f"{k}={ans[k]['choice']}" for k in ("family", "seniority") if k in ans]
            print(f"  {l['anzsco_224712']} {l['split']:5} {d['anzsco'] or 0:>4} {l['company'][:22]:22} {l['title'][:40]:40} yes={','.join(yes)}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--scorer", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--threshold", type=float)
    p.add_argument("--cuts", default="15,40", help="Fit band cut points M,H")
    p.add_argument("--drill", action="store_true")
    p.add_argument("--json", help="Write the metrics to this file")
    args = p.parse_args()
    mod = importlib.import_module(args.scorer)
    labels = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))["jobs"]
    jobs = {j["ref_id"]: j for j in json.loads(PACK.read_text(encoding="utf-8"))}
    cuts = tuple(float(x) for x in args.cuts.split(","))
    res = analyze(mod, args.tag, labels, jobs, cuts, args.threshold)
    for split, m in res.items():
        pr = m["per_run"]
        f = lambda key: "/".join("-" if r[key] is None else (f"{r[key]:.2f}" if isinstance(r[key], float) else str(r[key])) for r in pr)  # noqa: E731
        print(f"[{split}] jobs={m['jobs']} runs={m['runs']}  TP={f('TP')} FP={f('FP')} FN={f('FN')} B_accept={f('B_accept')}/{pr[0]['B_total']}"
              f"  precision={f('precision')} recall={f('recall')}")
        print(f"   flip_rate={m['flip_rate']:.3f} noul_sd={m['noul_sd_mean']:.3f} decision_changes={m['decision_changes']}"
              f" fit_sd mean/max={m['fit_sd_mean']:.2f}/{m['fit_sd_max']:.2f} anzsco_sd mean/max={m['anzsco_sd_mean']:.2f}/{m['anzsco_sd_max']:.2f}")
        print(f"   fit spearman={m['fit_spearman']:.3f} band_agree={m['fit_band_agreement']:.2f}  fs_acc={m['fs_accuracy']}"
              f"  latency med/p95={m['latency_median_s']:.3f}/{m['latency_p95_s']:.3f}s tokens/job={m['input_tokens_per_job']:.0f} calls/job={m['calls_per_job']:.1f}")
    if args.json:
        Path(args.json).write_text(json.dumps(res, indent=1), encoding="utf-8")
    if args.drill:
        drill(mod, args.tag, labels, jobs, args.threshold)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
