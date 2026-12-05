"""Call JEV on the labeled jobs and save every raw answer.

Usage:
  python eval/jev/run_jev.py --scorer eval.jev.jev_test_baseline --runs 3 --tag baseline
  python eval/jev/run_jev.py --scorer jev_scorer --runs 3 --tag v2

Writes eval/jev/runs/<tag>/run<k>.jsonl.gz. One line per job with latency,
token usage and every answer (noul probability, score probabilities,
choice probabilities). analyze.py reads these files. It makes no call.
"""
from __future__ import annotations

import argparse
import gzip
import importlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

import jev_key  # noqa: E402

PACK = ROOT / "eval" / "data" / "jev_run_20261024_pack.json"


def _requests(mod, questions, job):
    """A scorer may split its questions over several calls with requests(job).
    Otherwise it makes one call: job_state(job) with build_questions()."""
    if hasattr(mod, "requests"):
        return mod.requests(job)
    return {"all": (mod.job_state(job), questions)}


def call(client, mod, questions, job, model):
    row = {"ref_id": job["ref_id"], "latency_s": 0.0, "calls": 0, "model": None,
           "usage": {"input_tokens": 0, "output_tokens": 0}, "answers": {}}
    for name, (state, qs) in _requests(mod, questions, job).items():
        for attempt in range(4):
            started = time.perf_counter()
            try:
                response = client.system_one(state=state, questions=qs, model=model)
                break
            except Exception as error:  # noqa: BLE001
                if attempt == 3:
                    return {"ref_id": job["ref_id"], "error": f"{name}: {type(error).__name__}: {error}"}
                time.sleep(2 * (attempt + 1))
        row["latency_s"] = round(row["latency_s"] + time.perf_counter() - started, 3)
        row["calls"] += 1
        row["model"] = response.model
        for k, v in response.usage.model_dump().items():
            row["usage"][k] = row["usage"].get(k, 0) + (v or 0)
        row["answers"].update({k: v.model_dump() for k, v in response.answers.items()})
    return row


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--scorer", required=True, help="Module that defines build_questions() and job_state(job).")
    p.add_argument("--tag", required=True)
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--first-run", type=int, default=1)
    p.add_argument("--labels", default=str(HERE / "labels.json"))
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--population", action="store_true", help="Score all 842 jobs in the pack, not only the labeled ones.")
    args = p.parse_args()

    jev_key.load()
    from typesafe_sdk import TypeSafeClient

    mod = importlib.import_module(args.scorer)
    questions = mod.build_questions() if hasattr(mod, "build_questions") else None
    wanted = {j["ref_id"] for j in json.loads(Path(args.labels).read_text(encoding="utf-8"))["jobs"]}
    jobs = [j for j in json.loads(PACK.read_text(encoding="utf-8")) if args.population or j["ref_id"] in wanted]
    out_dir = HERE / "runs" / args.tag
    out_dir.mkdir(parents=True, exist_ok=True)
    model = getattr(mod, "MODEL", "jev-latest")
    print(f"{args.scorer}: {len(jobs)} jobs, model {model}")
    with TypeSafeClient(model=model) as client:
        for k in range(args.first_run, args.first_run + args.runs):
            started = time.perf_counter()
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                rows = list(pool.map(lambda j: call(client, mod, questions, j, model), jobs))
            wall = time.perf_counter() - started
            path = out_dir / f"run{k}.jsonl.gz"
            path.write_bytes(gzip.compress("".join(json.dumps(r) + "\n" for r in rows).encode("utf-8"), mtime=0))
            errors = sum("error" in r for r in rows)
            print(f"run {k}: {len(rows) - errors} ok, {errors} errors, wall {wall:.1f}s -> {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
