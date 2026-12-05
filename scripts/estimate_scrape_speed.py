"""Replay run 20261025_035606_0067 through scrape_pool with the measured per-task times.

Times come from the run's card logs ("-- board ... elapsed" lines): each board's time per
query, minus the fixed pause the old serial loop added after it. The replay runs the three
cards at once, as the orchestrator does, with the real slot files, rests and block cut-off,
sped up SCALE times. Glassdoor refused every request in that run (403), so it raises Blocked.

    python scripts/estimate_scrape_speed.py [--per-site 2] [--browsers 4] [--scale 400]
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scrape_pool import Blocked, Task, run_tasks  # noqa: E402

MEASURED = {
    "AI Enablement": (20, {"linkedin": 16.7, "seek": 19.0, "efinancialcareers": 11.2, "indeed": 10.8, "glassdoor": 2.7}, 2141),
    "ANZSCO 224712": (27, {"linkedin": 11.9, "seek": 16.6, "efinancialcareers": 9.4, "indeed": 17.7, "glassdoor": 2.7}, 2841),
    "Bank-only": (42, {"linkedin": 191.6, "seek": 6.8, "efinancialcareers": 4.8, "indeed": 2.5}, 10278),
}
LAUNCH_S = 2.0
REST_S = 16.0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-site", type=int, default=2)
    ap.add_argument("--browsers", type=int, default=4)
    ap.add_argument("--scale", type=float, default=400.0)
    a = ap.parse_args()
    slot_dir = Path(tempfile.mkdtemp(prefix="scrape_slots_"))
    finished: dict[str, float] = {}
    t0 = time.monotonic()

    def card(name: str) -> None:
        queries, per_board, _ = MEASURED[name]
        tasks = [Task(index=i, board=b, item={}) for i, (q, b) in
                 enumerate((q, b) for q in range(queries) for b in per_board)]

        def run(task: Task):
            time.sleep((LAUNCH_S + per_board[task.board]) / a.scale)
            if task.board == "glassdoor":
                raise Blocked("glassdoor", 403)
            return []
        run_tasks(tasks, run, slot_dir=slot_dir, per_site=a.per_site, max_browsers=a.browsers,
                  pause=REST_S / a.scale, backoff=30 / a.scale, log=lambda s: None, poll=0.5 / a.scale)
        finished[name] = (time.monotonic() - t0) * a.scale

    threads = [threading.Thread(target=card, args=(n,)) for n in MEASURED]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    print(f"per-site {a.per_site}, browsers {a.browsers}")
    for name, (_, _, old) in MEASURED.items():
        print(f"  {name:<14} before {old / 60:6.1f} min   after {finished[name] / 60:6.1f} min")
    old, new = max(m[2] for m in MEASURED.values()), max(finished.values())
    print(f"  Run all scrape  before {old / 60:6.1f} min   after {new / 60:6.1f} min   ({old / new:.1f}x)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
