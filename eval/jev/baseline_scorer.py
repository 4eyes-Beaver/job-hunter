"""The scoring rule of jev_test.py (main before 7556eee, L291-317; frozen copy in eval/jev/jev_test_baseline.py), applied to saved raw answers.

jev_test.score_one calls the API and scores in one step. This module repeats only
its arithmetic, so analyze.py can score saved runs without a new call.
Decision follows the import contract in app.py: ANZSCO_224712_SCORE 0 -> Skip, above 0 -> review.
"""
from __future__ import annotations

from eval.jev.jev_test_baseline import ANZSCO_CONTEXT, ANZSCO_CORE, ANZSCO_EXCLUSIONS, FIT_DIMS, MODEL, NOUL_YES, build_questions, job_state  # noqa: F401

NOUL_KEYS = [f"anzsco_{k}" for k in ANZSCO_CORE] + [f"anzsco_{k}" for k in ANZSCO_CONTEXT] + list(ANZSCO_EXCLUSIONS)


def decide(answers: dict, job: dict, threshold: float = NOUL_YES) -> dict:
    fit = min(100.0, sum(round(answers[k]["score"] / 4.0 * s["weight"], 1) for k, s in FIT_DIMS.items()))
    yes = lambda k: answers[k]["noul"] >= threshold  # noqa: E731
    core = sum(yes(f"anzsco_{k}") for k in ANZSCO_CORE)
    context = sum(yes(f"anzsco_{k}") for k in ANZSCO_CONTEXT)
    excl = sum(yes(k) for k in ANZSCO_EXCLUSIONS)
    anzsco = 0 if core == 0 else min(100, max(0, core * 14 + context * 6 - 20 * excl) if excl else core * 14 + context * 6)
    return {"fit": round(fit, 1), "anzsco": anzsco, "decision": "accept" if anzsco > 0 else "reject", "fs": None}
