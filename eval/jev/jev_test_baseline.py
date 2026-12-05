#!/usr/bin/env python3
"""
JEV test — TypeSafe System One judgement for profile fit + ANZSCO 224712.

Reads JEV_API_KEY from .env (mapped to TYPESAFE_API_KEY).
Does not touch the production database.

Design (docs.typesafe.ai):
- Atomic questions. One judgment per question.
- Score rubrics are ordered descriptive levels, specific to the dimension.
- Noul for yes/no task and exclusion checks.
- Choice for closed-set lane.
- Weights, floors, and gates live in code. Change a coefficient, not a prompt.

Usage:
  pip install typesafe-sdk
  python jev_test.py
  python jev_test.py --pack <FILE.json>

Default: read every job-pack .json directly under exports/packs/ and process each.
--pack overrides the default and processes only that file.
Each pack is scored in batches of 100. Each batch is appended to that pack's CSV.
When the pack is exhausted the CSV is sorted: ANZSCO_224712_SCORE desc, then FIT_SCORE desc.
Example:
  python jev_test.py --pack exports/packs/auto_score_pack_20261018_s1_n100.json
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
if not os.environ.get("TYPESAFE_API_KEY") and os.environ.get("JEV_API_KEY"):
    os.environ["TYPESAFE_API_KEY"] = os.environ["JEV_API_KEY"]

from typesafe_sdk import Choice, Noul, Score, TypeSafeClient  # noqa: E402

ROOT = Path(__file__).resolve().parent
MODEL = "jev-latest"
BATCH_SIZE = 100
CONCURRENT = 3
NOUL_YES = 0.55

from jev_scorer import PROFILE

FIT_DIMS = {
    "ops_trans": {
        "weight": 30,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require operations transformation, methods analysis, process re-engineering, "
            "operating-model design, work redesign, process mapping, capacity/workload analysis or continuous improvement "
            "that matches the candidate's evidence (operating-model case, portfolio prioritised on modelled return, "
            "~1,880 workhours/month peak release, redesign of six settlement roles into investigation/control work)? "
            "This is the primary ANZSCO 224712 Organisation and Methods Analyst alignment."
        ),
        "levels": [
            "No methods, process, operating-model or work-design requirement.",
            "Process or improvement appears only as a preferred skill or minor exposure.",
            "Some process improvement or continuous improvement as a requirement, but not the core of the role.",
            "Clear methods analysis, process mapping, work redesign or operating-model work as a regular requirement.",
            "Central requirement is methods analysis, operating-model design, process re-engineering or work redesign.",
        ],
    },
    "ai_delivery": {
        "weight": 20,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require AI delivery, AI enablement, building AI agents or skills, "
            "AI solution architecture, low-code/no-code AI with business teams, or production AI automation "
            "that matches the candidate's evidence (built 21 AI agents and 17 skills, catalogue of 120+ agents and 150+ skills, "
            "enablement sessions teaching non-technical staff to build governed agents, RPA/Power Automate/Python delivery)?"
        ),
        "levels": [
            "No AI building, enablement, agent/skill delivery or AI architecture requirement.",
            "AI building or enablement appears only as a preferred skill or minor interest.",
            "Some AI enablement, agent building or low-code AI work as a requirement, but not central.",
            "Clear requirement to build, configure, deploy or architect AI agents, skills or automation with business teams.",
            "Central requirement is AI delivery, agent/skill building, AI enablement or AI solution architecture.",
        ],
    },
    "pay_sett": {
        "weight": 15,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require payments, settlement, treasury, reconciliation, liquidity, funding or multi-currency operations "
            "that match the candidate's evidence (cross-border payments and FX settlement across 50+ currencies, "
            "liquidity/funding/hedging, multi-currency settlement over a ~100-to-180 account estate)?"
        ),
        "levels": [
            "No payments, settlement or treasury requirement.",
            "Payments mentioned only as industry context or preferred exposure.",
            "Some payments or reconciliation exposure as a requirement, not the core.",
            "Clear requirement in payment operations, settlement, reconciliation or treasury.",
            "Central requirement is cross-border payments, FX settlement or multi-currency treasury operations.",
        ],
    },
    "prog_delivery": {
        "weight": 10,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require programme delivery, cross-functional change, steering-committee work, "
            "executive engagement, adoption or release management "
            "that matches the candidate's evidence (six-month governance programme with four executive co-sponsors, "
            "platform redesign across seven domains and 600+ users)?"
        ),
        "levels": [
            "No programme, change or stakeholder delivery requirement.",
            "Stakeholders or change mentioned only in passing or as preferred.",
            "Some change or coordination work as a requirement, not delivery ownership.",
            "Clear requirement to lead cross-functional delivery, change or executive engagement.",
            "Central requirement is programme delivery with executive sponsors or enterprise change.",
        ],
    },
    "auto_data": {
        "weight": 10,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require automation, RPA, workflow, data pipeline, dashboard or platform delivery "
            "that matches the candidate's evidence (RPA, Power Automate, Python, SQL, AWS automation and operational dashboards)?"
        ),
        "levels": [
            "No automation, data or platform delivery requirement.",
            "Tools mentioned only as preferred or nice-to-have.",
            "Some automation or reporting work as a requirement, not ownership.",
            "Clear requirement to build or operate automation, data pipelines or platforms.",
            "Central requirement is production automation, data platforms or technical delivery of operational tools.",
        ],
    },
    "ai_gov": {
        "weight": 5,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require AI governance, responsible AI, AI risk tiering, AI asset catalogue/registry "
            "or framework authorship "
            "that matches the candidate's evidence (nine-component framework aligned to APRA CPS 230 / ISO/IEC 42001 / EU AI Act, "
            "catalogue of 120+ agents and 150+ skills with owner/risk-tier/lifecycle/attestation)?"
        ),
        "levels": [
            "No AI governance, responsible AI or risk-tiering requirement.",
            "AI governance mentioned only as a preferred skill or minor interest.",
            "Some AI policy or risk work as a requirement, but not central.",
            "Clear requirement to design or operate AI governance, risk controls or catalogue.",
            "Central requirement is AI governance framework authorship, risk tiering or agent/skill catalogue.",
        ],
    },
    "leadership": {
        "weight": 5,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require line management, team leadership, mentoring or capability transfer "
            "that matches the candidate's evidence (line management of teams of up to seven, "
            "enablement sessions teaching non-technical staff to build governed agents)?"
        ),
        "levels": [
            "No leadership, mentoring or capability-transfer requirement.",
            "Leadership mentioned only as a soft skill or preferred.",
            "Some mentoring or enablement as a requirement, not ownership of a team or capability.",
            "Clear requirement to lead a team or transfer capability.",
            "Central requirement is line management, team leadership or enterprise capability transfer.",
        ],
    },
    "strategy": {
        "weight": 5,
        "instructions": (
            "Count both explicit duties and preferred/desirable/exposure skills if they appear in the job ad. "
            "How strongly does the job require business case, ROI, benefits realisation, investment prioritisation or roadmap work "
            "that matches the candidate's evidence (portfolio prioritised on modelled return, structured ROI assessment before engagement)?"
        ),
        "levels": [
            "No strategy or benefits requirement.",
            "Strategy mentioned only as context or preferred.",
            "Some business case or benefits work as a requirement, not central.",
            "Clear requirement to build business cases or track benefits.",
            "Central requirement is strategy, investment prioritisation or benefits realisation.",
        ],
    },
}

ANZSCO_CORE = {
    "t4": "The job requires work study: analysing existing or proposed methods and procedures, including administrative or clerical procedures.",
    "t5": "The job requires recording or analysing workflow charts, records, reports, manuals, or job descriptions.",
    "t6": "The job requires preparing proposals to revise methods, procedures, workflows, or job functions.",
    "t7": "The job requires implementing approved recommendations, issuing revised instructions, or drafting procedure manuals.",
    "t8": "The job requires reviewing operating procedures and advising of departures from procedures or standards.",
}
ANZSCO_CONTEXT = {
    "t1": "The job requires analysing or evaluating current systems and structures.",
    "t2": "The job requires discussing current systems with staff or observing systems in operation.",
    "t3": "The job requires directing the organisation toward more efficient methods or developing solutions to organisational problems.",
}
ANZSCO_EXCLUSIONS = {
    "ex_ict": "The genuine duties are ICT Business Analyst or systems analyst work: system requirements, solution design, or software specifications, not organisational methods.",
    "ex_swe": "The genuine duties are software engineering or development: writing production code as the occupation, not using automation as an instrument of methods work.",
    "ex_pm": "The genuine duties are product management: owning a product roadmap and backlog as the occupation, not methods analysis.",
    "ex_mgr": "The genuine duties are control of a function, workforce, or budget with no methods, process, or procedure analysis.",
    "ex_consult": "The genuine duties are client advice sold as engagements, with no internal methods, procedure, or work-design output.",
}

LANES = {
    "OPS_TRANS": "Operations transformation, process excellence, operating model, methods analysis",
    "AI_GOV": "AI governance, responsible AI, model risk, policy authorship as the job",
    "PAY_SETT": "Payments, settlement, treasury, reconciliation operations",
    "WORK_DESIGN": "Work design, workforce effectiveness, job redesign",
    "FIN_CRIME": "AML, CTF, KYC, fraud, compliance operations",
    "PROG_DELIVERY": "Programme, PMO, delivery manager, benefits realisation",
    "AI_PRODUCT": "AI product builder, agents, skills, low-code enablement with business teams",
    "OTHER": "None of the above",
}


def build_questions() -> dict:
    questions = {}
    for key, spec in FIT_DIMS.items():
        questions[key] = Score(instructions=spec["instructions"], criteria=spec["levels"])
    for key, text in ANZSCO_CORE.items():
        questions[f"anzsco_{key}"] = Noul(instructions=text)
    for key, text in ANZSCO_CONTEXT.items():
        questions[f"anzsco_{key}"] = Noul(instructions=text)
    for key, text in ANZSCO_EXCLUSIONS.items():
        questions[key] = Noul(instructions=text)
    questions["lane"] = Choice(
        instructions="Which lane best describes the main duties of this job? Judge duties, not the title.",
        criteria=LANES,
    )
    questions["seniority"] = Choice(
        instructions="What seniority does this role require relative to a manager who has led teams and enterprise programmes?",
        criteria={
            "too_junior": "Individual contributor or analyst with no ownership",
            "match": "Manager, lead, or senior specialist with ownership",
            "stretch": "Head or senior manager, still hands-on",
            "too_senior": "Executive or C-suite with no delivery",
        },
    )
    return questions


def job_state(job: dict) -> str:
    return (
        f"{PROFILE}\n\n"
        f"JOB TO JUDGE\n"
        f"Title: {job.get('title') or ''}\n"
        f"Company: {job.get('company') or ''}\n"
        f"Location: {job.get('location') or ''}\n"
        f"Description:\n{(job.get('description') or '')[:3500]}"
    )


def _yes(response, key: str) -> bool:
    return float(response.nouls[key].noul) >= NOUL_YES


def score_one(client: TypeSafeClient, job: dict, questions: dict) -> dict:
    response = client.system_one(state=job_state(job), questions=questions, model=MODEL)

    fit = 0.0
    dims = {}
    for key, spec in FIT_DIMS.items():
        raw = float(response.scores[key].score)
        norm = raw / 4.0
        points = round(norm * spec["weight"], 1)
        dims[key] = points
        fit += points
    fit = round(min(100.0, fit), 1)

    core_hits = sum(1 for k in ANZSCO_CORE if _yes(response, f"anzsco_{k}"))
    context_hits = sum(1 for k in ANZSCO_CONTEXT if _yes(response, f"anzsco_{k}"))
    exclusions = [k for k in ANZSCO_EXCLUSIONS if _yes(response, k)]

    if core_hits == 0:
        anzsco = 0
    else:
        anzsco = core_hits * 14 + context_hits * 6
        if exclusions:
            anzsco = max(0, anzsco - 20 * len(exclusions))
        anzsco = min(100, anzsco)

    return {
        "ref_id": job.get("ref_id"),
        "company": job.get("company"),
        "title": job.get("title"),
        "FIT_SCORE": fit,
        "lane": response.choices["lane"].choice,
        "seniority": response.choices["seniority"].choice,
        "ANZSCO_224712_SCORE": anzsco,
        "core_hits": core_hits,
        "context_hits": context_hits,
        "exclusions": "|".join(exclusions),
        **{f"dim_{k}": dims[k] for k in FIT_DIMS},
    }


def _is_job_pack(path: Path, payload) -> bool:
    """True when payload is a list of job rows (not a manifest or progress file)."""
    if path.name in {"latest.json", "scoring_progress.json"}:
        return False
    if not isinstance(payload, list) or not payload:
        return False
    first = payload[0]
    return isinstance(first, dict) and ("ref_id" in first or "title" in first)


def _load_pack(path: Path):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"Skip {path.name}: {error}")
        return None
    if not _is_job_pack(path, payload):
        print(f"Skip {path.name}: not a job pack")
        return None
    return payload


def _resolve_packs(pack_arg: str | None) -> list[Path]:
    if pack_arg:
        path = Path(pack_arg)
        if not path.is_absolute():
            path = ROOT / path
        if not path.exists():
            raise SystemExit(f"Input JSON not found: {path}")
        return [path]
    pack_dir = ROOT / "exports" / "packs"
    if not pack_dir.is_dir():
        raise SystemExit(f"Pack directory not found: {pack_dir}")
    paths = sorted(pack_dir.glob("*.json"))
    if not paths:
        raise SystemExit(f"No .json files under {pack_dir}")
    return paths


def _csv_fieldnames(row: dict) -> list[str]:
    """Stable column order: identity, scores, then remaining fields."""
    preferred = [
        "ref_id",
        "company",
        "title",
        "ANZSCO_224712_SCORE",
        "FIT_SCORE",
        "lane",
        "seniority",
        "core_hits",
        "context_hits",
        "exclusions",
    ]
    ordered = [k for k in preferred if k in row]
    ordered.extend(k for k in row.keys() if k not in ordered)
    return ordered


def _append_batch(out: Path, rows: list[dict]) -> None:
    """Write header on first batch, then append later batches to the same file."""
    if not rows:
        return
    fieldnames = _csv_fieldnames(rows[0])
    write_header = not out.exists() or out.stat().st_size == 0
    with out.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def _sort_csv(out: Path) -> int:
    """Sort finished CSV: ANZSCO_224712_SCORE desc, then FIT_SCORE desc."""
    with out.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        rows = list(reader)
    if not rows:
        return 0

    def key(row: dict) -> tuple[float, float]:
        try:
            anzsco = float(row.get("ANZSCO_224712_SCORE") or 0)
        except ValueError:
            anzsco = 0.0
        try:
            fit = float(row.get("FIT_SCORE") or 0)
        except ValueError:
            fit = 0.0
        return (anzsco, fit)

    rows.sort(key=key, reverse=True)
    with out.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, quoting=csv.QUOTE_ALL, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def _score_batch(client, batch: list[dict], questions) -> list[dict]:
    results = []
    with ThreadPoolExecutor(max_workers=CONCURRENT) as pool:
        futures = {pool.submit(score_one, client, job, questions): job for job in batch}
        for fut in as_completed(futures):
            job = futures[fut]
            try:
                row = fut.result()
                results.append(row)
                print(
                    f"  {row['company']} | {(row['title'] or '')[:36]}  "
                    f"FIT={row['FIT_SCORE']}  ANZSCO={row['ANZSCO_224712_SCORE']}  "
                    f"lane={row['lane']}  core={row['core_hits']}"
                )
            except Exception as error:
                print(f"  FAIL {job.get('ref_id')}: {error}")
    return results


def _process_pack(client, pack_path: Path, questions, out_dir: Path, stamp: str) -> int:
    jobs = _load_pack(pack_path)
    if jobs is None:
        return 0
    stem = pack_path.stem
    out = out_dir / f"jev_test_{stem}_{stamp}.csv"
    if out.exists():
        out.unlink()

    total = len(jobs)
    n_batches = (total + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"JEV test: {pack_path.name}")
    print(f"Jobs: {total}  batch_size: {BATCH_SIZE}  batches: {n_batches}  concurrent: {CONCURRENT}")
    print(f"Model: {MODEL}")
    print(f"CSV: {out}")

    written = 0
    for start in range(0, total, BATCH_SIZE):
        batch = jobs[start : start + BATCH_SIZE]
        batch_no = start // BATCH_SIZE + 1
        print(f"  Batch {batch_no}/{n_batches}: {len(batch)} job(s)")
        results = _score_batch(client, batch, questions)
        _append_batch(out, results)
        written += len(results)
        print(f"  Appended {len(results)} row(s) to {out.name} ({written}/{total})")

    if written == 0:
        print(f"  no rows written for {pack_path.name}")
        return 0

    sorted_n = _sort_csv(out)
    print(f"  Sorted {sorted_n} row(s): ANZSCO_224712_SCORE desc, FIT_SCORE desc")
    print(f"  Wrote {out}")
    return written


def main() -> int:
    if not os.environ.get("TYPESAFE_API_KEY"):
        raise SystemExit("Set JEV_API_KEY or TYPESAFE_API_KEY in .env")

    p = argparse.ArgumentParser(description="JEV test against one pack or every pack under exports/packs/")
    p.add_argument(
        "--pack",
        required=False,
        metavar="FILE",
        help="Optional path to one input pack JSON. Omit to process every .json under exports/packs/.",
    )
    args = p.parse_args()

    pack_paths = _resolve_packs(args.pack)
    questions = build_questions()
    out_dir = ROOT / "exports" / "packs" / "JEV"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    print(f"Packs to process: {len(pack_paths)}")
    total = 0
    with TypeSafeClient(model=MODEL) as client:
        for pack_path in pack_paths:
            total += _process_pack(client, pack_path, questions, out_dir, stamp)
    print(f"\nDone. {total} row(s) across {len(pack_paths)} pack file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
