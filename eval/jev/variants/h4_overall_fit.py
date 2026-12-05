"""H4: add one holistic fit question next to the eight weighted dimensions. Fit = the holistic score x 25."""
from typesafe_sdk import Score

import jev_scorer as js
from jev_scorer import MODEL, NOUL_YES  # noqa: F401

OVERALL = Score(
    instructions=("Judge the duties and requirements that the ad states. How well does the candidate's evidence match "
                  "what this job needs, as a whole? Seniority, domain and the main duties all count."),
    criteria=["No match: different occupation or domain.",
              "Weak match: one minor overlap.",
              "Partial match: some duties match, the core does not.",
              "Strong match: most core duties match the candidate's evidence.",
              "Very strong match: the core duties are what the candidate has done."])


def requests(job):
    r = js.requests(job)
    if r:
        state, qs = r["fit"]
        r["fit"] = (state, {**qs, "overall": OVERALL})
    return r


def decide(answers, job, **kw):
    d = js.decide(answers, job, **kw)
    if answers:
        d["fit"] = round(answers["overall"]["score"] * 25, 1)
    return d
