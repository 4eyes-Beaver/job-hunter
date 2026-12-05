"""JEV rules v2: title gates, level, score blend and tier. Pure functions of the ad and the JEV answers.

Decided by the user on 2026-11-15 after a replay on the labelled jobs (see memory.md):
  - Duties decide ANZSCO 224712. The title never feeds that score. Title rules are separate gates here.
  - A purely Analyst title is a skip. Business Analyst only at Senior level or above.
  - A risk, resilience, compliance or audit title is a skip unless it also names process improvement,
    automation or transformation.
  - An engineering family with a process, AI enablement or transformation title goes to review, never highlight.
  - Sponsorship text in the ad forces a highlight. It also adds OFFER_BOOST to the score.
  - Score = 0.6 fit + 0.4 ANZSCO. 60 or more is highlight. 40 or more is review. Below 40 is skip.
  - A Director, Head or Other level, a Business Analyst title, or 3 or more risk-domain phrases caps highlight at review.
Decided on 2026-11-23: a required ITIL certificate, or required experience in a zero-overlap industry (medical device and similar),
  is a skip. An OR alternative or a finance-like word on the same line keeps the job. See requirement_gate.
Decided on 2026-12-02: ai_delivery_enablement (business-side AI lead, transformation or adoption roles) is an allowed family
  and can reach highlight by score. The Director, Head and Other level cap still applies. Searches stay Sydney only.
Salary, contract and visa are not here. They run before JEV in jev_filters.py.
"""
from __future__ import annotations

import re

import jev_filters

ALLOWED_FAMILIES = {
    "methods_process_improvement",
    "operations_business_analysis",
    "change_management",
    "ict_business_analysis",
    "project_program_management",
    "client_consulting",
    "operations_processing",
    "line_or_executive_manager",
    "ai_delivery_enablement",
}
W_FIT, W_ANZ, OFFER_BOOST = 0.6, 0.4, 15
TIER_HIGH, TIER_MID = 60, 40
EX_ENGINEER = 0.55

SENIOR_TITLE = re.compile(r"\b(senior|snr|sr\.?|lead|principal|head|manager|director|chief|vp|gm|partner)\b", re.I)
BA = re.compile(r"business analyst|\bba\b", re.I)
DOMAIN_TITLE = re.compile(r"resilien|\brisk\b|complian|\baudit|\baml\b|\bctf\b|fraud|regulatory|\bgrc\b|cps ?230|cps ?234|"
                          r"privacy|financial crime|\bsox\b|quality (assurance|control)|\bqa\b", re.I)
IMPROVE = re.compile(r"continuous improvement|process improvement|business improvement|operational excellence|transformation|"
                     r"automation|\bai\b|enablement|optimi[sz]ation|organi[sz]ation and methods|\bo&m\b", re.I)
DOMAIN_JD = re.compile(r"operational risk|resilience|credit risk|market risk|internal audit|\bsox\b|aml/ctf|anti-money|prudential|"
                       r"cps ?230|apra|compliance framework|regulatory reporting|clinical|underwriting|actuar|"
                       r"tax (return|compliance)|quality management system|iso ?9001|\bgmp\b", re.I)

CERTIFICATE = re.compile(r"\bitil\b[^\n]{0,40}?(certif|foundation|practitioner)|(certif|foundation|practitioner)[^\n]{0,40}?\bitil\b", re.I)
ZERO_OVERLAP = re.compile(r"medical device|\bmedtech\b|iso ?13485|21 ?cfr|\bmdsap\b|\btga\b|\bfda\b|medical record|clinical trial|"
                          r"pharmaceutical", re.I)
OVERLAP = re.compile(r"\bbank|financ|payment|insurance|wealth|fintech|consult|corporate", re.I)
REQUIREMENT = re.compile(r"experience|years|demonstrated|proven|knowledge of|essential|required|certif|qualif|you'll do well|"
                         r"you will have|you.ll bring", re.I)
OPTIONAL = re.compile(r"desirable|preferred|nice to have|advantageous|highly regarded|bonus|an asset|beneficial|a plus", re.I)
OR_ALTERNATIVE = re.compile(r"\bor\b\s+(?!itil|foundation|practitioner|certif)\w|/", re.I)


def requirement_gate(desc: str) -> str | None:
    """Reason to skip when a requirement line demands an ITIL certificate or experience in a zero-overlap industry.

    An OR alternative rescues a certificate line. A line that also names a finance-like industry rescues an industry line.
    """
    for line in (desc or "").splitlines():
        if OPTIONAL.search(line):
            continue
        if CERTIFICATE.search(line) and not OR_ALTERNATIVE.search(CERTIFICATE.sub("", line)):
            return "required certificate (ITIL)"
        if ZERO_OVERLAP.search(line) and REQUIREMENT.search(line) and not OVERLAP.search(line):
            return "required experience in a zero-overlap industry"
    return None


def offered(text: str) -> bool:
    """The ad offers sponsorship (a negated phrase such as "no sponsorship" does not count)."""
    return any(not jev_filters._OFFER_NEG.search(text[max(0, m.start() - 30):m.start()]) for m in jev_filters._OFFER.finditer(text))


def level_from_title(title: str) -> str:
    t = title or ""
    if re.search(r"\bdirector\b|\bhead\b|\bvp\b|chief", t, re.I):
        return "Director"
    if re.search(r"\bsenior manager\b|\bsnr manager\b|\bprincipal\b", t, re.I):
        return "Senior Manager"
    if re.search(r"\b(manager|lead|managing)\b", t, re.I):
        return "Manager"
    if re.search(r"\b(senior|snr|sr\.?)\b", t, re.I):
        return "Senior Analyst"
    if re.search(r"\b(analyst|officer|coordinator|associate|specialist|advisor|adviser|administrator|graduate|"
                 r"intern|assistant)\b", t, re.I):
        return "Analyst"
    return "Other"


def judge(job: dict, family: str | None, fit: float | None, anzsco: float | None, ex_engineer: float = 0.0) -> tuple[str, str]:
    """Return (tier, reason). tier is "highlight", "review" or "skip"."""
    title, desc = job.get("title") or "", job.get("description") or ""
    level = job.get("title_level") or level_from_title(title)
    if DOMAIN_TITLE.search(title) and not IMPROVE.search(title):
        return "skip", "risk/compliance domain title"
    if level == "Analyst" and not SENIOR_TITLE.search(title):
        return "skip", "analyst title (too junior)"
    if BA.search(title) and not SENIOR_TITLE.search(title):
        return "skip", "business analyst below senior"
    gate = requirement_gate(desc)
    if gate:
        return "skip", gate
    is_offer = offered(f"{title}\n{desc}")
    engineering = family == "engineering" or ex_engineer >= EX_ENGINEER
    rescue = engineering and bool(IMPROVE.search(title))
    if not rescue:
        if family not in ALLOWED_FAMILIES:
            return "skip", f"family {family}"
        if engineering:
            return "skip", "ex_engineer"
    score = W_FIT * (fit or 0) + W_ANZ * (anzsco or 0) + (OFFER_BOOST if is_offer else 0)
    tier = "highlight" if score >= TIER_HIGH else ("review" if score >= TIER_MID else "skip")
    if tier == "skip":
        return "skip", "score low"
    if is_offer:
        tier = "highlight"
    elif rescue:
        tier = "review"
    capped = level in ("Director", "Head", "Other") or bool(BA.search(title)) or len(DOMAIN_JD.findall(desc)) >= 3
    if capped and tier == "highlight" and not is_offer:
        tier = "review"
    return tier, "sponsorship text" if is_offer else ("engineering with process title" if rescue else "ok")
