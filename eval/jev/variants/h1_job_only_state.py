"""H1: ask the ANZSCO questions about the ad alone, without the owner's profile in the state.
Same questions and the same arithmetic as the baseline. Fit questions keep the profile."""
from eval.jev.jev_test_baseline import FIT_DIMS, MODEL, build_questions as _all, job_state  # noqa: F401
from eval.jev.baseline_scorer import NOUL_YES, decide  # noqa: F401


def ad_state(job: dict) -> str:
    return (f"JOB AD\nTitle: {job.get('title') or ''}\nCompany: {job.get('company') or ''}\n"
            f"Location: {job.get('location') or ''}\nDescription:\n{(job.get('description') or '')[:3500]}")


def requests(job: dict) -> dict:
    qs = _all()
    anz = {k: v for k, v in qs.items() if k.startswith(("anzsco_", "ex_"))}
    fit = {k: v for k, v in qs.items() if k not in anz}
    return {"anzsco": (ad_state(job), anz), "fit": (job_state(job), fit)}
