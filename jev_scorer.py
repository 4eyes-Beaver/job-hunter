"""JEV (TypeSafe System One) scorer for ANZSCO 224712, fit to candidate, and financial services.

Two calls per job:
  1. "ad" call. The state is the ad alone. Questions: ANZSCO tasks, disqualifiers,
     occupation family, financial services.
  2. "fit" call. The state is the owner's profile plus the ad. Question: one 5-level fit score.

JEV answers each question. This module makes every decision in code:
  - An ad with no description gives decision "unknown" and blank scores.
  - Hard skip filters (jev_filters.py) run first: salary under the floor, contract or temporary work,
    citizen or PR only. A hit gives decision "reject", ANZSCO 0 and a reason that starts "Hard skip:".
    No JEV call is made. The canary does not use them.
  - A hard disqualifier (ex_engineer, ex_product) gives decision "reject" and ANZSCO 0.
    Soft disqualifiers (ex_ict, ex_manager, ex_line_manager, ex_consult) and expanded families
    (change_management, ict_business_analysis, risk_compliance_audit) no longer hard-reject.
    Adjusted 2026-10-27 after review of jobs the user ultimately applied to.
  - "accept" needs at least MIN_CORE core tasks (T4-T8) at noul >= NOUL_YES.
  - Financial services: the banks roster first, then the JEV noul. A noul between
    FS_LOW and FS_HIGH gives None (not known).

Pipeline use (orchestrator.py runs this file for run-all and auto-score):
  python jev_scorer.py                  score every pack in exports/packs, import, archive
  python jev_scorer.py --dryrun FILE    score one pack into exports/packs/DRYRUN; no DB, no archive
  python jev_scorer.py --canary IN OUT  score the golden jobs in IN; write the answers to OUT; no DB

Each scored pack also gets a stats file in exports/packs/STATS (rows, errors by
category, decisions, tokens, latency, import counts). run_health.py reads it.

Import contract (app.py, import_scores.py): ANZSCO_224712_SCORE blank = unknown,
0 = reject (Skip), above 0 = review (Pending Review). Passed is only your own pass;
Rejected is only an employer rejection.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from typesafe_sdk import Choice, Noul, Score

import jev_calls
import jev_filters
import jev_rules
from job_db import resolve_db_path

ROOT = Path(__file__).resolve().parent
MODEL = "jev-latest"
BANKS = ROOT / "database" / "banks_sydney.json"
MIN_DESCRIPTION_CHARS = 200
NOUL_YES = 0.55
MIN_CORE = 2
FS_LOW, FS_HIGH = 0.35, 0.65
CORE_MARK, CONTEXT_MARK = 14, 6

PROFILE_FILE = ROOT / "local_only" / "candidate_profile.txt"
PROFILE = PROFILE_FILE.read_text(encoding="utf-8").strip() if PROFILE_FILE.exists() else ""

_NOT_GENERIC = ("General words such as continuous improvement, efficiency, transformation or "
                "best practice are not enough. ")
_OWN_WORK = "The work must be the employer's own work, not a client's business, an IT system, data, or a product."

ANZSCO_CORE = {
    "t4": ("The ad lists, as a duty of this role, analysing how the employer's own work is done: "
           "existing or proposed work methods, procedures or processes (work study).",
           _NOT_GENERIC + "Analysis of software, data, risk ratings, finance, clinical care or a client's business does not count."),
    "t5": ("The ad lists, as a duty of this role, recording or analysing workflow charts, process maps, "
           "procedure manuals, operating records or job descriptions.",
           "Requirements documents, user stories, technical specifications, audit workpapers, data reports "
           "and dashboards do not count."),
    "t6": ("The ad lists, as a duty of this role, preparing recommendations to change work methods, "
           "procedures, workflows, team structures or job functions.",
           "Recommendations about products, software, investments, strategy, risk ratings or deliverables "
           "for clients do not count."),
    "t7": ("The ad lists, as a duty of this role, putting approved method or procedure changes into effect: "
           "issuing revised instructions, writing procedure manuals, or embedding new ways of working.",
           "Implementing software, systems, products, projects for clients or general change communications "
           "does not count."),
    "t8": ("The ad lists, as a duty of this role, reviewing operating procedures and reporting where work "
           "departs from the procedures or standards.",
           "Financial audit, regulatory compliance, clinical quality and IT checks do not count unless they "
           "check how work is done against the employer's procedures."),
}
ANZSCO_CONTEXT = {
    "t1": ("The ad lists, as a duty of this role, evaluating the employer's current organisational "
           "systems, structures or operating model.", _OWN_WORK),
    "t2": ("The ad lists, as a duty of this role, talking with staff about how they work or observing "
           "work in operation.", _OWN_WORK),
    "t3": ("The ad lists, as a duty of this role, developing solutions to organisational problems or "
           "moving the organisation to more efficient work methods.", _NOT_GENERIC + _OWN_WORK),
}
DISQUALIFIERS = {
    "ex_ict": ("The main work is ICT business analysis or systems analysis: system requirements, user "
               "stories, functional specifications or IT solution design.",
               "The main work is not ICT requirements or IT solution design."),
    "ex_engineer": ("The main work is engineering: writing software, building data or AI systems, cloud, "
                    "network or DevOps work, or civil, mechanical or industrial engineering.",
                    "The main work is not engineering."),
    "ex_product": ("The main work is product management or product ownership: a product roadmap, "
                   "backlog or product features.",
                   "The main work is not product management."),
    "ex_manager": ("The role runs a function, department, site, operation or service, and managing its "
                   "people, budget or results is the main responsibility.",
                   "The role is an analyst, specialist or lead who does the analysis work, even if it "
                   "supervises a few people."),
    "ex_consult": ("The role does consulting, advisory, implementation or professional services work for "
                   "external clients or customers.",
                   "The role works on the employer's own organisation."),
    "ex_line_manager": ("The ad states that the role has direct reports or leads a team of staff as a core duty.",
                        "The ad does not state direct reports or team leadership as a core duty."),
}
HARD_DISQUALIFIERS = ("ex_engineer", "ex_product")
PRODUCT_RESCUE = re.compile(r"\bai\b|transformation|automation", re.I)

FAMILIES = {
    "methods_process_improvement": "Organisation and methods analysis, process improvement or work design of the employer's own work.",
    "operations_business_analysis": "Business analysis whose output is the employer's own processes and procedures, not IT requirements.",
    "change_management": "Change management or change communications.",
    "ict_business_analysis": "ICT business analysis or system requirements.",
    "engineering": "Hands-on software, data, AI, cloud, network or other engineering.",
    "ai_delivery_enablement": ("Business-side AI delivery: owns AI use cases or initiatives, requirements, "
                               "adoption and enablement across teams. Does not build the AI hands-on."),
    "client_consulting": "Consulting or implementation work for clients.",
    "line_or_executive_manager": "A manager or executive who runs a function, team, budget or site.",
    "hr_recruitment_training": "HR, recruitment, people and culture or training.",
    "project_program_management": "Project or program management.",
    "risk_compliance_audit": "Risk, compliance, internal audit or quality assurance.",
    "finance_accounting": "Finance, accounting, payroll or FP&A.",
    "operations_processing": "Operational processing, case work, customer service or rostering.",
    "product_marketing_sales_strategy": "Product, marketing, sales, growth or strategy.",
    "data_analytics_reporting": "Data analysis, reporting or data governance.",
    "other": "Any other occupation.",
}
ALLOWED_FAMILIES = jev_rules.ALLOWED_FAMILIES
FS_QUESTION = ("The hiring employer is a financial services firm: a bank, credit union, building society, "
               "insurer, superannuation fund, wealth or asset manager, broker, payments, lending or trading "
               "company. If a recruiter posted the ad, judge the hiring client. Judge the employer, not its customers.",
               "The hiring employer is not a financial services firm.")

FIT_QUESTION = (
    "Judge the duties and requirements that the ad states. How well does the candidate's evidence match "
    "what this job needs, as a whole? Seniority, domain and the main duties all count.")
FIT_LEVELS = [
    "No match: different occupation or domain.",
    "Weak match: one minor overlap.",
    "Partial match: some duties match, the core does not.",
    "Strong match: most core duties match the candidate's evidence.",
    "Very strong match: the core duties are what the candidate has done.",
]
FIT_BANDS = (37.0, 69.0)


def ad_questions() -> dict:
    qs = {}
    for k, (true, false) in {**ANZSCO_CORE, **ANZSCO_CONTEXT}.items():
        qs[f"anzsco_{k}"] = Noul(instructions=true, criteria={"true": true, "false": false})
    for k, (true, false) in DISQUALIFIERS.items():
        qs[k] = Noul(instructions=true, criteria={"true": true, "false": false})
    qs["family"] = Choice(instructions="Which occupation best describes the main duties of this job? Judge the duties, not the title.",
                          criteria=FAMILIES)
    qs["fs"] = Noul(instructions=FS_QUESTION[0], criteria={"true": FS_QUESTION[0], "false": FS_QUESTION[1]})
    return qs


def fit_questions() -> dict:
    return {"fit": Score(instructions=FIT_QUESTION, criteria=FIT_LEVELS)}


def ad_text(job: dict) -> str:
    return (f"JOB AD\nTitle: {job.get('title') or ''}\nCompany: {job.get('company') or ''}\n"
            f"Location: {job.get('location') or ''}\nDescription:\n{job.get('description') or ''}")


def has_description(job: dict) -> bool:
    return len((job.get("description") or "").strip()) >= MIN_DESCRIPTION_CHARS


def requests(job: dict) -> dict:
    """The calls to make for one job, as {name: (state, questions)}. Empty when the ad has no text."""
    if not has_description(job):
        return {}
    return {"ad": (ad_text(job), ad_questions()),
            "fit": (f"{PROFILE}\n\n{ad_text(job)}", fit_questions())}


_ROSTER: list[str] | None = None


def _roster() -> list[str]:
    global _ROSTER
    if _ROSTER is None:
        from jev_rubric import load_bank_names
        _ROSTER = load_bank_names(BANKS) if BANKS.is_file() else []
    return _ROSTER


def financial_services(job: dict, answers: dict) -> tuple[bool | None, str]:
    from jev_rubric import roster_match
    if roster_match(job.get("company") or "", _roster()):
        return True, "roster"
    p = answers.get("fs", {}).get("noul")
    if p is None:
        return None, "none"
    if p >= FS_HIGH:
        return True, "jev"
    if p <= FS_LOW:
        return False, "jev"
    return None, "jev_unsure"


GATES = ("disqualifiers", "family")


def rules_fingerprint() -> dict[str, str]:
    """Short hashes of what decides a job. The canary stores them in its baseline.

    rules:   how decide() turns answers into a decision (thresholds, gates, allowed families).
    prompts: what JEV is asked (profile, questions, criteria). A new prompt can move the answers.
    A change in either one explains a flipped golden job. The model name is stored beside them, not in them.
    """
    def digest(parts: dict) -> str:
        return hashlib.sha256(json.dumps(parts, sort_keys=True, default=list).encode("utf-8")).hexdigest()[:12]

    return {
        "rules": digest({"noul_yes": NOUL_YES, "min_core": MIN_CORE, "fs": [FS_LOW, FS_HIGH],
                         "marks": [CORE_MARK, CONTEXT_MARK], "gates": GATES,
                         "hard_disqualifiers": sorted(HARD_DISQUALIFIERS), "allowed_families": sorted(ALLOWED_FAMILIES)}),
        "prompts": digest({"profile": PROFILE, "core": ANZSCO_CORE, "context": ANZSCO_CONTEXT,
                           "disqualifiers": DISQUALIFIERS, "families": FAMILIES, "fs": FS_QUESTION,
                           "fit": [FIT_QUESTION, FIT_LEVELS]}),
    }


def decide(answers: dict, job: dict, threshold: float = NOUL_YES, min_core: int = MIN_CORE,
           gates: tuple[str, ...] = GATES, disqualifiers: tuple[str, ...] | None = None) -> dict:
    if not answers:
        return {"fit": None, "anzsco": None, "decision": "unknown", "fs": financial_services(job, {})[0],
                "reason": "the ad has no description"}
    fit = round(float(answers["fit"]["score"]) * 25, 1)
    p = lambda k: float(answers[k]["noul"])  # noqa: E731
    core = [k for k in ANZSCO_CORE if p(f"anzsco_{k}") >= threshold]
    context = [k for k in ANZSCO_CONTEXT if p(f"anzsco_{k}") >= threshold]
    fs = financial_services(job, answers)[0]
    raw = sum(CORE_MARK * p(f"anzsco_{k}") for k in ANZSCO_CORE) + sum(CONTEXT_MARK * p(f"anzsco_{k}") for k in ANZSCO_CONTEXT)
    anzsco = max(1, round(100 * raw / (CORE_MARK * len(ANZSCO_CORE) + CONTEXT_MARK * len(ANZSCO_CONTEXT))))
    blocked = []
    if "disqualifiers" in gates:
        rescued = {"ex_engineer"} | ({"ex_product"} if PRODUCT_RESCUE.search(job.get("title") or "") else set())
        hard = [k for k in (disqualifiers or HARD_DISQUALIFIERS) if k not in rescued]
        blocked += [k for k in hard if p(k) >= threshold]
    if blocked:
        return {"fit": fit, "anzsco": 0, "decision": "reject", "fs": fs, "reason": "disqualified: " + ", ".join(blocked)}
    if "family" in gates:
        tier, why = jev_rules.judge(job, answers["family"]["choice"], fit, anzsco, p("ex_engineer"))
        if tier == "skip":
            return {"fit": fit, "anzsco": 0, "decision": "reject", "fs": fs, "reason": f"v2: {why}"}
    return {"fit": fit, "anzsco": anzsco, "decision": "accept", "fs": fs,
            "reason": f"core {','.join(core)}; context {','.join(context) or '-'}"}


PACK_DIR = ROOT / "exports" / "packs"
CSV_DIR = PACK_DIR / "CSV"
CSV_ARCHIVE_DIR = CSV_DIR / "OLD_CSV"
JSON_ARCHIVE_DIR = PACK_DIR / "OLD"
DRYRUN_DIR = PACK_DIR / "DRYRUN"
STATS_DIR = PACK_DIR / "STATS"
PROGRESS = PACK_DIR / "scoring_progress.json"
WORKERS = 6
AUTO_IMPORT = True
UNLOCK_LIVE = False
CSV_FIELDS = ["ref_id", "company", "title", "FIT_SCORE", "FIT_BAND", "ANZSCO_224712_SCORE", "ANZSCO_EVIDENCE",
              "JEV_DECISION", "JEV_FAMILY", "JEV_REASON", "IS_FINANCIAL_SERVICES", "financial_services_source",
              "jev_model", "jev_input_tokens", "jev_latency_ms", "jev_answers", "error"]


def fit_band(fit: float | None) -> str:
    if fit is None:
        return ""
    return "H" if fit >= FIT_BANDS[1] else "M" if fit >= FIT_BANDS[0] else "L"


def ask(client, job: dict, calls: list | None = None) -> dict:
    """Call JEV for one job. Returns {answers, model, input_tokens}. Raises on an API error.

    Each call (ad, fit), worked or failed, is appended to `calls` for the jev_calls table.
    """
    answers, model, tokens = {}, "", 0
    for name, (state, questions) in requests(job).items():
        started = time.monotonic()
        call = {"question_set": name, "request_hash": jev_calls.request_hash(MODEL, state, questions),
                "created_at": jev_calls.now()}
        try:
            response = client.system_one(state=state, questions=questions, model=MODEL)
        except Exception as error:
            call.update(latency_ms=round((time.monotonic() - started) * 1000),
                        error_category=error_category(f"{type(error).__name__}: {error}") or "other")
            if calls is not None:
                calls.append(call)
            raise
        got = {k: v.model_dump() for k, v in response.answers.items()}
        answers.update(got)
        model, tokens = response.model, tokens + (response.usage.input_tokens or 0)
        if calls is not None:
            calls.append({**call, "model": response.model, "answers": got, "error_category": "",
                          "latency_ms": round((time.monotonic() - started) * 1000),
                          "tokens": response.usage.input_tokens or 0})
    return {"answers": answers, "model": model, "input_tokens": tokens}


def _compact(answers: dict) -> str:
    out = {}
    for k, a in answers.items():
        out[k] = round(a["noul"], 3) if a["type"] == "noul" else (a.get("choice") or round(a.get("score", 0), 3))
    return json.dumps(out, separators=(",", ":"))


def to_row(job: dict, result: dict | None, error: str = "") -> dict:
    """One CSV row. An API error gives decision "unknown" and a blank score, so the status stays put."""
    base = {"ref_id": str(job.get("ref_id") or ""), "company": job.get("company") or "", "title": job.get("title") or ""}
    if result is None:
        fs, source = financial_services(job, {})
        return {**base, "FIT_SCORE": "", "FIT_BAND": "", "ANZSCO_224712_SCORE": "", "ANZSCO_EVIDENCE": "",
                "JEV_DECISION": "unknown", "JEV_FAMILY": "", "JEV_REASON": f"JEV call failed: {error}"[:300],
                "IS_FINANCIAL_SERVICES": "" if fs is None else str(fs).lower(), "financial_services_source": source,
                "jev_model": "", "jev_input_tokens": "", "jev_answers": "", "error": error[:300]}
    answers = result["answers"]
    d = decide(answers, job)
    fs, source = financial_services(job, answers)
    evidence = " | ".join(f"{k.upper()} {answers['anzsco_' + k]['noul']:.2f}"
                          for k in {**ANZSCO_CORE, **ANZSCO_CONTEXT} if answers and answers["anzsco_" + k]["noul"] >= NOUL_YES)
    return {**base,
            "FIT_SCORE": "" if d["fit"] is None else d["fit"], "FIT_BAND": fit_band(d["fit"]),
            "ANZSCO_224712_SCORE": "" if d["anzsco"] is None else d["anzsco"], "ANZSCO_EVIDENCE": evidence,
            "JEV_DECISION": d["decision"], "JEV_FAMILY": answers.get("family", {}).get("choice", ""),
            "JEV_REASON": d["reason"], "IS_FINANCIAL_SERVICES": "" if fs is None else str(fs).lower(),
            "financial_services_source": source, "jev_model": result["model"],
            "jev_input_tokens": result["input_tokens"], "jev_answers": _compact(answers), "error": ""}


def error_category(error: str) -> str:
    """auth, rate_limit, timeout, schema or other. Read from the error text, which never holds the key."""
    text = error.lower()
    if not text:
        return ""
    if any(w in text for w in ("401", "403", "unauthor", "forbidden", "api key", "authentication")):
        return "auth"
    if any(w in text for w in ("429", "rate limit", "ratelimit", "too many requests", "quota")):
        return "rate_limit"
    if any(w in text for w in ("timeout", "timed out", "deadline")):
        return "timeout"
    if any(w in text for w in ("validation", "schema", "keyerror", "typeerror", "jsondecode", "pydantic")):
        return "schema"
    return "other"


def hard_skip_row(job: dict, verdict: jev_filters.Verdict) -> dict:
    """A reject row for a job that a hard filter skipped. No JEV call. ANZSCO 0 makes the import set Skip."""
    fs, source = financial_services(job, {})
    return {"ref_id": str(job.get("ref_id") or ""), "company": job.get("company") or "", "title": job.get("title") or "",
            "FIT_SCORE": "", "FIT_BAND": "", "ANZSCO_224712_SCORE": 0, "ANZSCO_EVIDENCE": "",
            "JEV_DECISION": "reject", "JEV_FAMILY": "", "JEV_REASON": _with_flags(verdict.reason, verdict),
            "IS_FINANCIAL_SERVICES": "" if fs is None else str(fs).lower(), "financial_services_source": source,
            "jev_model": "", "jev_input_tokens": "", "jev_answers": "", "error": ""}


def _with_flags(reason: str, verdict: jev_filters.Verdict) -> str:
    return f"{reason}; {verdict.flag_text}" if verdict.flags and reason else reason or verdict.flag_text


def score_job(client, job: dict, filters: bool = True) -> dict:
    """One CSV row. row["_calls"] holds every JEV call made for the job (see jev_calls.py).

    filters=True runs the hard skip filters first (jev_filters.py). A hit makes the row without a JEV call.
    The canary passes filters=False: it measures JEV, not these rules.
    """
    started = time.monotonic()
    verdict = jev_filters.check(job) if filters else jev_filters.Verdict()
    if verdict.skip:
        return {**hard_skip_row(job, verdict), "jev_latency_ms": "", "_calls": []}
    calls: list[dict] = []
    for attempt in range(3):
        mark = len(calls)
        try:
            result = ask(client, job, calls)
            row = to_row(job, result)
            if verdict.flags:
                row["JEV_REASON"] = _with_flags(row["JEV_REASON"], verdict)
            for c in calls[mark:]:
                c["attempt"] = attempt + 1
            _outcome(calls[mark:], job, result["answers"])
            break
        except Exception as error:  # noqa: BLE001 - any API failure leaves the job unknown
            last = f"{type(error).__name__}: {error}"
            for c in calls[mark:]:
                c["attempt"] = attempt + 1
            time.sleep(1 + attempt)
    else:
        row = to_row(job, None, last)
    row["jev_latency_ms"] = round((time.monotonic() - started) * 1000) if requests(job) else ""
    row["_calls"] = calls
    return row


def _outcome(calls: list[dict], job: dict, answers: dict) -> None:
    """Write the job's outcome from this call pair onto each worked call."""
    d = decide(answers, job)
    pq = jev_calls.deciding(answers, NOUL_YES, MIN_CORE, list(ANZSCO_CORE), list(DISQUALIFIERS), ALLOWED_FAMILIES)
    for c in calls:
        if not c.get("error_category"):
            c.update(jev_calls.outcome(d, pq))


def record_calls(rows: list[dict], jobs: list[dict], kind: str | None = None) -> int:
    """Write every call in rows (from score_pack) to jev_calls. kind "canary" marks golden jobs.

    Needs the database; a failure to write is printed and does not stop scoring.
    """
    from jev_rubric import roster_match
    run_id = os.environ.get("JEV_RUN_ID", "")
    out = []
    try:
        db = sqlite3.connect(str(resolve_db_path()), timeout=30)
        db.row_factory = sqlite3.Row
    except sqlite3.Error as error:
        print(f"  jev_calls not written: {type(error).__name__}")
        return 0
    try:
        for job, row in zip(jobs, rows):
            ref = str(job.get("ref_id") or "")
            stored = db.execute("SELECT base_url, length(description) AS n, json_extract(metadata_json, '$.search_mode') AS mode"
                                " FROM jobs WHERE ref_id = ? AND cluster = ? LIMIT 1",
                                (ref, job.get("cluster") or "")).fetchone() if kind != "canary" else None
            desc = job.get("description") or ""
            inputs = {"run_id": run_id, "ref_id": ref, "base_url": stored["base_url"] if stored else "",
                      "title": job.get("title") or "", "company": job.get("company") or "",
                      "source": job.get("cluster") or job.get("source") or "",
                      "category": (stored["mode"] if stored else None) or job.get("lane") or "",
                      "desc_chars": len(desc),
                      "desc_truncated": None if not stored or stored["n"] is None else int(len(desc) < stored["n"]),
                      "fs_roster": int(bool(roster_match(job.get("company") or "", _roster())))}
            for c in row.pop("_calls", []):
                flat, probs = jev_calls.split_answers(c.pop("answers", {}) or {})
                out.append({**inputs, **c, "call_kind": kind or c["question_set"],
                            "answers_json": json.dumps(flat, separators=(",", ":")),
                            "choice_probs_json": json.dumps(probs, separators=(",", ":")),
                            "created_at": c.get("created_at") or jev_calls.now()})
        return jev_calls.write(db, out)
    except sqlite3.Error as error:
        print(f"  jev_calls not written: {type(error).__name__}")
        return 0
    finally:
        db.close()


def pack_stats(name: str, jobs: list[dict], rows: list[dict], imported: dict | None, archived: bool) -> dict:
    """What run_health.py needs from one scored pack. No ad text, no key."""
    errors: dict[str, int] = {}
    for r in rows:
        cat = error_category(r["error"])
        if cat:
            errors[cat] = errors.get(cat, 0) + 1
    return {
        "pack": name,
        "packed": len(jobs),
        "rows": len(rows),
        "scored": sum(not r["error"] for r in rows),
        "errors": errors,
        "decisions": {d: sum(r["JEV_DECISION"] == d for r in rows) for d in ("accept", "reject", "unknown")},
        "models": sorted({r["jev_model"] for r in rows if r["jev_model"]}),
        "imported": imported,
        "archived": archived,
        "written_at": datetime.now().isoformat(timespec="seconds"),
        "jobs": [{k: r.get(k, "") for k in ("ref_id", "title", "JEV_DECISION", "JEV_FAMILY", "FIT_SCORE", "ANZSCO_224712_SCORE",
                                             "IS_FINANCIAL_SERVICES", "financial_services_source", "jev_model",
                                             "jev_input_tokens", "jev_latency_ms", "jev_answers")}
                 | {"error_category": error_category(r["error"])} for r in rows],
    }


def write_stats(stats: dict) -> Path:
    STATS_DIR.mkdir(parents=True, exist_ok=True)
    out = STATS_DIR / f"{Path(stats['pack']).stem}.json"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(stats, indent=1), encoding="utf-8")
    tmp.replace(out)
    return out


def score_pack(client, jobs: list[dict], filters: bool = True) -> list[dict]:
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(lambda j: score_job(client, j, filters), jobs))


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, extrasaction="ignore", quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerows(rows)


def load_progress() -> dict | None:
    try:
        return json.loads(PROGRESS.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_progress(data: dict) -> None:
    data["updated_at"] = datetime.now().isoformat(timespec="seconds")
    PROGRESS.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _archive(path: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / path.name
    if dest.exists():
        dest = dest_dir / f"{path.stem}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{path.suffix}"
    return Path(shutil.move(str(path), str(dest)))


def _fit_score(raw):
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _parse_flag(raw) -> bool | None:
    text = str(raw if raw is not None else "").strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    return None


def import_fit_csvs(paths, unlock_live: bool = False) -> dict:
    """Score 0 -> Skip (job_db.SCORER_REJECT_STATUS). Score > 0 -> Pending Review. Blank score -> status unchanged.

    Only New / Apply / Watch rows move (job_db.SCORE_MOVABLE). Any other status, set after the export,
    stays unless unlock_live.

    Also writes jobs.is_financial_services (true / false / blank = NULL) and the JEV
    decision fields into metadata. A blank score never changes status: unknown is not a pass.
    """
    from job_db import (
        BY_JEV,
        SCORER_REJECT_STATUS,
        STATUS_REVIEWED,
        JobDB,
        ProtectedStatusError,
        resolve_db_path,
        score_may_move,
    )

    counts = {"files": 0, "rows": 0, "updated": 0, "same": 0, "missing": 0, "locked": 0, "bad": 0, "unscored": 0}
    fs_column_ok = True
    log = []
    accepted = []
    db_path = resolve_db_path()
    db = JobDB(db_path)
    try:
        for path in paths:
            counts["files"] += 1
            name = path.name
            try:
                handle = path.open(encoding="utf-8-sig", newline="")
            except OSError as error:
                counts["bad"] += 1
                log.append(f"[bad] {name} unreadable: {error}")
                continue
            with handle:
                reader = csv.DictReader(handle)
                fields = [str(c).strip() for c in (reader.fieldnames or [])]
                if "ref_id" not in fields or "ANZSCO_224712_SCORE" not in fields:
                    counts["bad"] += 1
                    log.append(f"[bad] {name} needs columns ref_id and ANZSCO_224712_SCORE")
                    continue
                accepted.append(path)
                for rec in reader:
                    rec = {str(k).strip(): v for k, v in rec.items() if k is not None}
                    counts["rows"] += 1
                    ref_id = str(rec.get("ref_id") or "").strip()
                    if ref_id.endswith(".0"):
                        ref_id = ref_id[:-2]
                    score = _fit_score(rec.get("ANZSCO_224712_SCORE"))
                    decision = str(rec.get("JEV_DECISION") or "").strip()
                    if not ref_id or (score is None and not decision):
                        counts["bad"] += 1
                        log.append(f"[bad] {name} ref_id={ref_id or '?'} score={rec.get('ANZSCO_224712_SCORE')!r}")
                        continue
                    matches = db.find_by_ref_id(ref_id)
                    exact = [m for m in matches if str(m.get("ref_id")) == ref_id]
                    rows = exact or matches
                    if not rows:
                        counts["missing"] += 1
                        log.append(f"[miss] {ref_id}  {rec.get('company') or ''} — {rec.get('title') or ''}")
                        continue
                    fs_value = _parse_flag(rec.get("IS_FINANCIAL_SERVICES"))
                    jev_patch = {
                        "jev_decision": decision,
                        "jev_family": str(rec.get("JEV_FAMILY") or ""),
                        "jev_reason": str(rec.get("JEV_REASON") or ""),
                        "anzsco_224712_score": score,
                        "is_financial_services": fs_value,
                        "financial_services_source": str(rec.get("financial_services_source") or ""),
                    }
                    for row in rows:
                        if fs_column_ok and "IS_FINANCIAL_SERVICES" in fields:
                            try:
                                db.set_financial_services(row["base_url"], row["ref_id"], fs_value)
                            except sqlite3.OperationalError as error:
                                fs_column_ok = False
                                log.append(f"[warn] is_financial_services column missing ({error}). "
                                           "Run: python migrate_add_financial_services.py --apply")
                        if score is None:
                            try:
                                db.merge_metadata(row["base_url"], row["ref_id"], jev_patch)
                            except ProtectedStatusError:
                                pass
                            counts["unscored"] += 1
                            log.append(f"[unscored] {ref_id} stays {row.get('status')}  decision={decision}")
                            continue
                        target = SCORER_REJECT_STATUS if score == 0 else STATUS_REVIEWED
                        current = row.get("status") or ""
                        if not score_may_move(current) and not unlock_live:
                            try:
                                db.merge_metadata(row["base_url"], row["ref_id"], jev_patch)
                            except ProtectedStatusError:
                                pass
                            counts["locked"] += 1
                            log.append(f"[locked] {ref_id} stays {current}")
                            continue
                        try:
                            db.set_status(row["base_url"], row["ref_id"], target, force=unlock_live, by=BY_JEV)
                        except ProtectedStatusError as error:
                            counts["locked"] += 1
                            log.append(f"[locked] {ref_id}  {error}")
                            continue
                        patch = {
                            "fit_224712_score": score,
                            "fit_224712_gate": str(rec.get("gate") or ""),
                            "fit_224712_reviewer": str(rec.get("reviewer") or ""),
                            "fit_224712_keep": str(rec.get("keep_for_review") or ""),
                            "fit_224712_evidence": str(rec.get("evidence") or rec.get("ANZSCO_EVIDENCE") or ""),
                            "fit_224712_file": name,
                            "FIT_SCORE": rec.get("FIT_SCORE"),
                            "fit_band": rec.get("FIT_BAND"),
                            "jev_model": rec.get("jev_model"),
                            **jev_patch,
                        }
                        try:
                            db.merge_metadata(row["base_url"], row["ref_id"], patch)
                        except ProtectedStatusError:
                            pass
                        if current == target:
                            counts["same"] += 1
                            log.append(f"[same] {ref_id} already {target}  score={score}")
                        else:
                            counts["updated"] += 1
                            log.append(f"[ok] {ref_id}  {current} -> {target}  score={score}")
    finally:
        db.close()
    return {"counts": counts, "log": log, "accepted": accepted, "db": str(db_path)}


def _client():
    from typesafe_sdk import TypeSafeClient

    import jev_key
    if not jev_key.load():
        raise SystemExit("Set TYPESAFE_API_KEY (or JEV_API_KEY) in the environment or .env.")
    return TypeSafeClient(model=MODEL)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score job packs with JEV: fit to candidate, ANZSCO 224712, financial services.")
    parser.add_argument("--dryrun", metavar="FILE.json", help="Score one pack into exports/packs/DRYRUN. No DB, no archive.")
    parser.add_argument("--canary", nargs=2, metavar=("IN.json", "OUT.json"),
                        help="Score the golden jobs in IN.json and write the rows to OUT.json. No DB, no archive.")
    args = parser.parse_args(argv)
    if not PROFILE:
        print(f"Warning: no candidate profile at {PROFILE_FILE}; fit scores will ignore the candidate.", file=sys.stderr)
    from job_db import load_local_env
    load_local_env()
    client = _client()

    if args.canary:
        src, dst = (Path(p) for p in args.canary)
        golden = json.loads(src.read_text(encoding="utf-8"))
        rows = score_pack(client, golden, filters=False)
        record_calls(rows, golden, kind="canary")
        Path(dst).write_text(json.dumps(rows, indent=1), encoding="utf-8")
        print(f"Canary: {len(rows)} golden job(s) -> {dst}")
        return 0

    if args.dryrun:
        path = Path(args.dryrun)
        path = path if path.is_file() else PACK_DIR / args.dryrun
        rows = score_pack(client, json.loads(path.read_text(encoding="utf-8")))
        for r in rows:
            r.pop("_calls", None)
        out = DRYRUN_DIR / f"{path.stem}_jev_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        write_csv(out, rows)
        for r in rows:
            show = lambda v: "-" if v == "" else v  # noqa: E731 - 0 is a real score
            print(f"{r['JEV_DECISION']:7} ANZSCO={show(r['ANZSCO_224712_SCORE']):>3} FIT={show(r['FIT_SCORE']):>5} "
                  f"FS={r['IS_FINANCIAL_SERVICES'] or '?':5} {r['company'][:25]} | {r['title'][:50]}")
        print(f"Dry-run CSV: {out}")
        return 0

    progress = load_progress()
    if progress and progress.get("packs"):
        names = [n for n in progress["packs"] if n not in progress.get("completed", [])]
    else:
        names = sorted(p.name for p in PACK_DIR.glob("*.json") if p.name != PROGRESS.name and not p.name.startswith("latest"))
        progress = {"packs": names, "completed": [], "started_at": datetime.now().isoformat(timespec="seconds")}
    save_progress(progress)
    print(f"JEV scorer ({MODEL}): {len(names)} pack(s) in {PACK_DIR}")
    failed = []
    for name in names:
        path = PACK_DIR / name
        if not path.exists():
            print(f"Skip missing pack: {name}")
            progress.setdefault("completed", []).append(name)
            save_progress(progress)
            continue
        jobs = json.loads(path.read_text(encoding="utf-8"))
        started = time.monotonic()
        rows = score_pack(client, jobs)
        written = record_calls(rows, jobs)
        print(f"  {written} JEV call(s) written to jev_calls")
        errors = [r for r in rows if r["error"]]
        out = CSV_DIR / f"{path.stem}_fit_anzsco.csv"
        write_csv(out, rows)
        decisions = {d: sum(r["JEV_DECISION"] == d for r in rows) for d in ("accept", "reject", "unknown")}
        print(f"{name}: {len(rows)} job(s) in {time.monotonic() - started:.1f}s {decisions} -> {out.relative_to(ROOT)}")
        if errors:
            print(f"  {len(errors)} JEV call(s) failed, first: {errors[0]['error']}. Pack stays in exports/packs.")
            write_stats(pack_stats(name, jobs, rows, None, False))
            failed.append(name)
            continue
        summary = None
        if AUTO_IMPORT and rows:
            summary = import_fit_csvs([out], unlock_live=UNLOCK_LIVE)
            print(f"  Imported into {summary['db']}: {summary['counts']}")
            _archive(out, CSV_ARCHIVE_DIR)
            _archive(path, JSON_ARCHIVE_DIR)
            print(f"  Archived {name} to {JSON_ARCHIVE_DIR.relative_to(ROOT)}")
        stats = pack_stats(name, jobs, rows, summary["counts"] if summary else None, summary is not None)
        stats["imported_db"] = summary["db"] if summary else None
        write_stats(stats)
        progress.setdefault("completed", []).append(name)
        save_progress(progress)
    if failed:
        print(f"Stopped with {len(failed)} pack(s) not scored: {', '.join(failed)}. Progress file kept.")
        return 1
    PROGRESS.unlink(missing_ok=True)
    print("All packs scored.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
