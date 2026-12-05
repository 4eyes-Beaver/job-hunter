"""Run health: checks that make a quiet failure visible after each run.

orchestrator.execute() calls evaluate() when a run ends (done or failed). Each
check writes one row to the run_checks table. Jobs that need a person to look
again go into the job_flags table. api.py serves both to job-ops-system.

The check functions are pure: facts in, Check rows out. The functions that
read logs, packs, stats files and the database are at the bottom.

A check never changes a run state or a job status. docs/OBSERVABILITY.md gives
each check, its reason, its threshold and what to do when it fires.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Literal

from job_db import CUT_KEY, LEGACY_PACK_CUT, MAX_JD_ATTEMPTS, connect_uri, jd_summary, status_blocks_score_write

ROOT = Path(__file__).resolve().parent
PACK_DIR = ROOT / "exports" / "packs"
ARCHIVE_DIR = PACK_DIR / "OLD"
STATS_DIR = PACK_DIR / "STATS"
GOLDEN = ROOT / "eval" / "jev" / "canary.json"
THRESHOLDS_FILE = ROOT / "health_thresholds.json"

Severity = Literal["ok", "warn", "fail"]
RANK: dict[str, int] = {"ok": 0, "warn": 1, "fail": 2}

SCHEMA = """
CREATE TABLE IF NOT EXISTS run_checks (
    run_id     TEXT NOT NULL,
    "check"    TEXT NOT NULL,
    severity   TEXT NOT NULL CHECK (severity IN ('ok', 'warn', 'fail')),
    value      REAL,
    observed   TEXT,
    threshold  TEXT,
    detail     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (run_id, "check")
);
CREATE TABLE IF NOT EXISTS job_flags (
    ref_id     TEXT NOT NULL,
    flag       TEXT NOT NULL CHECK (flag IN ('near_threshold', 'fs_disagree', 'contradiction')),
    run_id     TEXT NOT NULL,
    detail     TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (ref_id, flag)
);
"""

DEFAULTS: dict[str, float] = {
    "short_description_warn": 0.10,
    "short_description_fail": 0.30,
    "capped_description_warn": 0.20,
    "accept_rate_warn": 0.05,
    "accept_rate_fail": 0.15,
    "unknown_share_warn": 0.10,
    "unknown_share_fail": 0.30,
    "fit_median_shift_warn": 15.0,
    "near_threshold_band": 0.07,
    "near_threshold_share_warn": 0.25,
    "canary_p_shift_fail": 0.10,
    "cost_ratio_warn": 2.0,
}


def thresholds() -> dict[str, float]:
    out = dict(DEFAULTS)
    path = Path(os.environ.get("JOB_HEALTH_THRESHOLDS") or THRESHOLDS_FILE)
    try:
        override = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return out
    out.update({k: float(v) for k, v in override.items() if k in DEFAULTS})
    return out


@dataclass(frozen=True)
class Check:
    check: str
    severity: Severity
    detail: str
    value: float | None = None
    observed: str | None = None
    threshold: str | None = None


@dataclass(frozen=True)
class Flag:
    ref_id: str
    flag: Literal["near_threshold", "fs_disagree", "contradiction"]
    detail: str


def worst(checks: Iterable[Check]) -> Severity:
    best: Severity = "ok"
    for c in checks:
        if RANK[c.severity] > RANK[best]:
            best = c.severity
    return best


def rollup(severities: Iterable[Severity], state: str) -> Severity | None:
    """The health of one run. The run's own failure comes first: a failed run is fail whatever its checks say.

    No checks and no failure gives None ("not checked"), never ok.
    """
    if state == "failed":
        return "fail"
    found = list(severities)
    if not found:
        return None
    return max(found, key=RANK.__getitem__)


def pack_scope(detail: dict, options: dict) -> Check:
    """What the run chose to score: its statuses and cap. Always ok; it explains the other counts."""
    statuses = detail.get("pack_statuses") or options.get("statuses") or ["New", "Apply", "Watch"]
    packed, total = detail.get("packed_jobs", 0), detail.get("eligible_jobs", 0)
    cap = options.get("max_jobs") or 0
    scrape = "score only, no scrape" if not options.get("categories") else "after the scrape"
    return Check("pack_scope", "ok",
                 f"Packed {packed} of {total} {'/'.join(statuses)} job(s), {scrape}"
                 + (f", capped at {cap}" if cap else "")
                 + (f"; {detail['already_in_other_packs']} already in a waiting pack" if detail.get("already_in_other_packs") else "")
                 + (f"; {detail['held_back_no_description']} held back with no description" if detail.get("held_back_no_description") else ""),
                 value=float(packed), observed="/".join(statuses), threshold=f"max {cap}" if cap else None)


def run_outcome(state: str, failed_step: str | None, error: str | None) -> Check:
    """Whether the run itself finished. The other checks only read what the run produced."""
    if state == "failed":
        step = failed_step or "an unknown"
        return Check("run_outcome", "fail",
                     f"The run failed at the {step} step: {error or 'no error was recorded'}. "
                     "The other checks only cover the steps before it.", 1, observed=failed_step, threshold="done")
    return Check("run_outcome", "ok", "The run finished every step.", 0, observed=state, threshold="done")


def _band(value: float, warn: float, fail: float | None = None) -> Severity:
    if fail is not None and value > fail:
        return "fail"
    return "warn" if value > warn else "ok"


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


_CARDS = re.compile(r"^\[(?P<board>[A-Za-z]+)\] cards(?: on page)?[:=]\s*(?P<n>\d+)")
_BLOCKED = re.compile(r"^\[(?P<board>[A-Za-z]+)\].*?(?:blocked status=(?P<code>\d+)|(?P<cf>Cloudflare-blocked))")


def board_input(card_logs: dict[str, str], card_states: dict[str, str]) -> Check:
    """A board that gives 0 cards or a block is not a success, even when its card exits 0."""
    seen: dict[tuple[str, str], int] = {}
    blocked: dict[tuple[str, str], str] = {}
    for card, text in card_logs.items():
        for line in text.splitlines():
            if m := _CARDS.match(line):
                key = (card, m["board"])
                seen[key] = seen.get(key, 0) + int(m["n"])
            elif m := _BLOCKED.match(line):
                blocked[(card, m["board"])] = f"HTTP {m['code']}" if m["code"] else "Cloudflare block"
    problems = [f"{b} ({c}): {why}" for (c, b), why in sorted(blocked.items())]
    problems += [f"{b} ({c}): 0 cards" for (c, b), n in sorted(seen.items()) if n == 0 and (c, b) not in blocked]
    failed_cards = sorted(c for c, s in card_states.items() if s == "failed")
    problems += [f"card {c} failed after its retries" for c in failed_cards]
    boards = set(seen) | set(blocked)
    dead = {k for k in boards if k in blocked or seen.get(k, 0) == 0}
    if boards and dead == boards:
        return Check("input_boards", "fail", "No board gave cards: " + "; ".join(problems), len(dead), threshold="0")
    if problems:
        return Check("input_boards", "warn", "Some boards gave no input: " + "; ".join(problems), len(problems),
                     threshold="0")
    return Check("input_boards", "ok", f"{len(boards)} board searches gave cards.", 0, threshold="0")


def descriptions(pack_desc: dict[str, str], db_desc: dict[str, str], t: dict[str, float],
                 min_chars: int = 200, known_cut: frozenset[str] = frozenset()) -> list[Check]:
    """Short ads go to JEV as unknown. A pack text shorter than the database text was cut on the way.

    known_cut: ref_ids the database flags as cut by an old pack writer (job_db.CUT_KEY). They are
    explained, so they do not count towards the one-length cap warning; the check names them instead.
    """
    n = len(pack_desc)
    if n == 0:
        return [Check("input_descriptions", "ok", "No rows were packed.", 0)]
    short = [r for r, d in pack_desc.items() if len(d.strip()) < min_chars]
    share = len(short) / n
    sev = _band(share, t["short_description_warn"], t["short_description_fail"])
    out = [Check("input_descriptions", sev,
                 f"{len(short)} of {n} packed ads ({_pct(share)}) have under {min_chars} characters. "
                 "JEV does not score them; they stay unknown.",
                 share, threshold=f"warn > {_pct(t['short_description_warn'])}, fail > {_pct(t['short_description_fail'])}")]
    cut = [r for r, d in pack_desc.items() if len(d) < len(db_desc.get(r, ""))]
    known = sorted(r for r in pack_desc if r in known_cut)
    lengths = [len(d) for r, d in pack_desc.items() if len(d) >= 1000 and r not in known_cut]
    cap = statistics.mode(lengths) if lengths else 0
    at_cap = sum(1 for x in lengths if x == cap)
    capped = at_cap >= 3 and at_cap / n > t["capped_description_warn"]
    if cut:
        out.append(Check("input_truncated", "fail",
                         f"{len(cut)} packed ads are shorter than the same ad in the database (first: {cut[0]}).",
                         len(cut), threshold="0"))
    elif capped:
        out.append(Check("input_truncated", "warn",
                         f"{at_cap} of {n} ads stop at exactly {cap} characters. The board or the scraper may cut them.",
                         at_cap, observed=str(cap), threshold=f"> {_pct(t['capped_description_warn'])} at one length"))
    elif known:
        out.append(Check("input_truncated", "ok",
                         f"Packed ads match the database text. {len(known)} of {n} were cut to {LEGACY_PACK_CUT} characters "
                         "by an old pack writer before they reached the database. They are flagged; the next scrape "
                         "stores their full text.", len(known), observed=str(LEGACY_PACK_CUT), threshold="0"))
    else:
        out.append(Check("input_truncated", "ok", "Packed ads match the database text.", 0, threshold="0"))
    return out


def process_trace(packs: dict[str, int], stats: dict[str, dict], archived: set[str], imported_jobs: int | None,
                  run_error: str) -> list[Check]:
    """packed -> scored -> imported, and a pack is in OLD only when every row in it was scored."""
    packed = sum(packs.values())
    scored = sum(s.get("scored", 0) for s in stats.values())
    out: list[Check] = []
    if packed == 0:
        out.append(Check("trace_scored", "ok", "No rows were packed.", 0, threshold="0"))
    elif scored < packed:
        why = f" Run error: {run_error}" if run_error and not stats else ""
        out.append(Check("trace_scored", "fail", f"{scored} of {packed} packed rows were scored.{why}",
                         scored, observed=str(packed), threshold=f"= {packed}"))
    else:
        out.append(Check("trace_scored", "ok", f"{scored} of {packed} packed rows were scored.",
                         scored, observed=str(packed), threshold=f"= {packed}"))

    bad = []
    for name in sorted(archived):
        s = stats.get(name)
        if s is None:
            bad.append(f"{name} has no stats file")
        elif s.get("scored", 0) < packs.get(name, s.get("packed", 0)):
            bad.append(f"{name} is in OLD with {s.get('scored', 0)} of {packs.get(name, s.get('packed', 0))} rows scored")
    if bad:
        out.append(Check("trace_archive", "fail", "A pack moved to OLD before it was fully scored: " + "; ".join(bad),
                         len(bad), threshold="0"))
    else:
        out.append(Check("trace_archive", "ok", f"{len(archived)} archived pack(s), each fully scored.", 0, threshold="0"))

    counts: dict[str, int] = {}
    for s in stats.values():
        for k, v in (s.get("imported") or {}).items():
            counts[k] = counts.get(k, 0) + int(v)
    if counts:
        landed = counts.get("updated", 0) + counts.get("same", 0)
        kept = {k: counts.get(k, 0) for k in ("unscored", "locked", "missing", "bad") if counts.get(k)}
        note = ", ".join(f"{v} {k}" for k, v in kept.items())
        sev: Severity = "fail" if counts.get("bad") else "warn" if counts.get("missing") else "ok"
        if imported_jobs is not None and imported_jobs < landed:
            sev = "fail"
            note = f"the database holds {imported_jobs} of them" + (f"; {note}" if note else "")
        out.append(Check("trace_imported", sev, f"{landed} scored rows imported" + (f" ({note})." if note else "."),
                         landed, observed=str(counts.get("rows", 0)), threshold="bad = 0, missing = 0"))
    return out


def jev_errors(stats: dict[str, dict]) -> Check:
    cats: dict[str, int] = {}
    for s in stats.values():
        for k, v in (s.get("errors") or {}).items():
            cats[k] = cats.get(k, 0) + int(v)
    total = sum(cats.values())
    if total == 0:
        return Check("jev_errors", "ok", "No JEV call failed.", 0, threshold="0")
    words = {"auth": "auth (401/403: key missing, wrong or expired)", "rate_limit": "rate limit (429)",
             "timeout": "timeout", "schema": "answer did not match the schema", "other": "other"}
    sev: Severity = "fail" if cats.get("auth") else "warn"
    return Check("jev_errors", sev, f"{total} JEV call(s) failed: " +
                 ", ".join(f"{v} {words.get(k, k)}" for k, v in sorted(cats.items())) + ".",
                 total, observed=json.dumps(cats, sort_keys=True), threshold="auth = 0")


def _answers(compact: str) -> dict:
    """Rebuild decide() input from the compact jev_answers column."""
    try:
        raw = json.loads(compact or "{}")
    except json.JSONDecodeError:
        return {}
    out = {}
    for k, v in raw.items():
        if isinstance(v, str):
            out[k] = {"type": "choice", "choice": v}
        elif k == "fit":
            out[k] = {"type": "score", "score": float(v)}
        else:
            out[k] = {"type": "noul", "noul": float(v)}
    return out


def _fit(raw) -> float | None:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def drift(jobs: list[dict], history_fit_medians: list[float], t: dict[str, float]) -> list[Check]:
    decided = [j for j in jobs if j.get("JEV_DECISION") in ("accept", "reject")]
    unknown = sum(j.get("JEV_DECISION") == "unknown" for j in jobs)
    out: list[Check] = []
    if decided:
        rate = sum(j["JEV_DECISION"] == "accept" for j in decided) / len(decided)
        out.append(Check("drift_accept_rate", _band(rate, t["accept_rate_warn"], t["accept_rate_fail"]),
                         f"JEV accepted {_pct(rate)} of {len(decided)} decided jobs. The eval baseline is about 1%.",
                         rate, threshold=f"warn > {_pct(t['accept_rate_warn'])}, fail > {_pct(t['accept_rate_fail'])}"))
    else:
        out.append(Check("drift_accept_rate", "ok", "No job got a decision in this run.", None))
    if jobs:
        share = unknown / len(jobs)
        out.append(Check("drift_unknown", _band(share, t["unknown_share_warn"], t["unknown_share_fail"]),
                         f"{unknown} of {len(jobs)} jobs ({_pct(share)}) are unknown (no ad text or a failed call).",
                         share, threshold=f"warn > {_pct(t['unknown_share_warn'])}, fail > {_pct(t['unknown_share_fail'])}"))
    fits = [f for f in (_fit(j.get("FIT_SCORE")) for j in decided) if f is not None]
    if fits:
        med = statistics.median(fits)
        bands = {"H": sum(f >= 69 for f in fits), "M": sum(37 <= f < 69 for f in fits), "L": sum(f < 37 for f in fits)}
        spread = f"H {bands['H']}, M {bands['M']}, L {bands['L']}"
        if history_fit_medians:
            base = statistics.median(history_fit_medians)
            shift = med - base
            sev: Severity = "warn" if abs(shift) > t["fit_median_shift_warn"] else "ok"
            out.append(Check("drift_fit", sev, f"Median fit {med:.1f} against {base:.1f} in recent runs ({spread}).",
                             med, observed=f"{base:.1f}", threshold=f"|shift| <= {t['fit_median_shift_warn']:g}"))
        else:
            out.append(Check("drift_fit", "ok", f"Median fit {med:.1f} ({spread}). First run with fit scores: "
                             "this sets the baseline.", med))
    return out


def review_flags(jobs: list[dict], t: dict[str, float]) -> tuple[list[Flag], list[Check]]:
    import jev_rules
    import jev_scorer as js

    flags: list[Flag] = []
    band = t["near_threshold_band"]
    for j in jobs:
        ref, stored = str(j.get("ref_id")), j.get("JEV_DECISION")
        answers = _answers(j.get("jev_answers") or "")
        if stored not in ("accept", "reject") or not answers:
            continue
        job = {"company": "", "ref_id": ref, "title": j.get("title") or ""}
        try:
            rule = js.decide(answers, job)
        except (KeyError, TypeError, ValueError):
            flags.append(Flag(ref, "contradiction", "The stored answers are incomplete; the rule cannot decide."))
            continue
        family = answers.get("family", {}).get("choice", "")
        if rule["decision"] != stored:
            flags.append(Flag(ref, "contradiction", f"Stored decision {stored}, but the rule gives {rule['decision']}."))
        elif (stored == "accept" and family not in js.ALLOWED_FAMILIES
              and not (family == "engineering" and jev_rules.IMPROVE.search(job["title"]))):
            flags.append(Flag(ref, "contradiction", f"Accepted with the disallowed family {family}."))
        score = _fit(j.get("ANZSCO_224712_SCORE"))
        if stored == "accept" and score == 0 or stored == "reject" and score:
            flags.append(Flag(ref, "contradiction", f"Decision {stored} with ANZSCO score {score:g}."))
        near = []
        for k, a in answers.items():
            if a["type"] != "noul" or k == "fs" or abs(a["noul"] - js.NOUL_YES) > band:
                continue
            nudged = {**answers, k: {**a, "noul": js.NOUL_YES - band - 0.01 if a["noul"] >= js.NOUL_YES
                                     else js.NOUL_YES + band + 0.01}}
            if js.decide(nudged, job)["decision"] != rule["decision"]:
                near.append(f"{k} {a['noul']:.2f}")
        if near:
            flags.append(Flag(ref, "near_threshold", f"{', '.join(near)} decides it "
                              f"(threshold {js.NOUL_YES}, band ±{band:g})."))
        fs_p = answers.get("fs", {}).get("noul")
        if j.get("financial_services_source") == "roster" and fs_p is not None and fs_p <= js.FS_LOW:
            flags.append(Flag(ref, "fs_disagree", f"The banks roster says financial services; JEV says not (p {fs_p:.2f})."))

    decided = sum(j.get("JEV_DECISION") in ("accept", "reject") for j in jobs) or 1
    by = {k: [f for f in flags if f.flag == k] for k in ("near_threshold", "fs_disagree", "contradiction")}
    near_share = len({f.ref_id for f in by["near_threshold"]}) / decided
    checks = [
        Check("review_near_threshold", _band(near_share, t["near_threshold_share_warn"]),
              f"{len(by['near_threshold'])} jobs are within ±{band:g} of the threshold on a deciding answer. "
              "They have a Check scoring badge.", len(by["near_threshold"]),
              threshold=f"warn > {_pct(t['near_threshold_share_warn'])} of decided jobs"),
        Check("review_fs_disagree", "warn" if by["fs_disagree"] else "ok",
              f"{len(by['fs_disagree'])} jobs where the banks roster and JEV disagree on financial services.",
              len(by["fs_disagree"]), threshold="0"),
        Check("review_contradiction", "fail" if by["contradiction"] else "ok",
              f"{len(by['contradiction'])} jobs where the stored decision contradicts the rule"
              + (f" (first: {by['contradiction'][0].ref_id}: {by['contradiction'][0].detail})" if by["contradiction"] else "")
              + ".", len(by["contradiction"]), threshold="0"),
    ]
    return flags, checks


def _flip_text(r: dict, base: dict) -> str:
    who = ", ".join(x for x in (str(r.get("title") or "").strip(), str(r.get("company") or "").strip()) if x)
    return f"{r.get('ref_id')} {base.get('decision')} -> {r.get('JEV_DECISION')}" + (f" ({who})" if who else "")


def _baseline_models(baseline: dict[str, dict]) -> set[str]:
    return {str(b["model"]) for b in baseline.values() if b.get("model")}


def _changed_parts(then: dict | None, now: dict | None) -> list[str]:
    return [k for k in ("rules", "prompts") if (then or {}).get(k) != (now or {}).get(k)]


def canary(rows: list[dict], baseline: dict[str, dict], t: dict[str, float],
           fingerprint: dict[str, str] | None = None) -> Check:
    """Golden jobs scored again. A flipped decision or a probability shift means JEV behaviour changed.

    The baseline keeps the rules fingerprint and the model it was recorded with. A flip after the rules or
    prompts changed is expected, so it warns. A flip with the same rules, or any change of model, fails.
    A baseline without a fingerprint cannot tell, so it warns.
    """
    if not rows:
        return Check("canary", "warn", "The canary did not run.", None)
    if not baseline:
        return Check("canary", "ok", f"Baseline recorded from {len(rows)} golden jobs. Later runs compare to it.", 0)
    flips, shifts, errors = [], [], []
    worst_shift = 0.0
    for r in rows:
        ref = str(r.get("ref_id"))
        base = baseline.get(ref)
        if base is None:
            continue
        if r.get("error"):
            errors.append(ref)
            continue
        if r.get("JEV_DECISION") != base.get("decision"):
            flips.append(_flip_text(r, base))
        now, then = json.loads(r.get("jev_answers") or "{}"), base.get("answers") or {}
        for k, v in now.items():
            if isinstance(v, (int, float)) and isinstance(then.get(k), (int, float)) and k != "fit":
                d = abs(float(v) - float(then[k]))
                worst_shift = max(worst_shift, d)
                if d > t["canary_p_shift_fail"]:
                    shifts.append(f"{ref} {k} {then[k]:.2f} -> {v:.2f}")
    thr = f"no flip; |shift| <= {t['canary_p_shift_fail']:g}"
    if flips or shifts:
        fps = {json.dumps(b.get("fingerprint"), sort_keys=True) for b in baseline.values()}
        then_fp = next((b.get("fingerprint") for b in baseline.values() if b.get("fingerprint")), None) \
            if len(fps) == 1 else None
        changed = _changed_parts(then_fp, fingerprint) if then_fp and fingerprint else []
        then_models = _baseline_models(baseline)
        now_models = {str(r["jev_model"]) for r in rows if r.get("jev_model") and not r.get("error")}
        model_note = (f"model {', '.join(sorted(then_models))} -> {', '.join(sorted(now_models))}"
                      if then_models and now_models and then_models != now_models else "")
        body = "; ".join(flips + shifts[:4])
        observed = f"{len(flips)} flips"
        hint = " To accept the new behaviour: python run_health.py --rebaseline-canary."
        if not then_fp:
            return Check("canary", "warn", f"rules unknown (the baseline has no rules fingerprint); {len(flips)} flips: {body}."
                         + (f" The {model_note}." if model_note else "") + hint, worst_shift, observed=observed, threshold=thr)
        if model_note or (shifts and "prompts" not in changed) or not changed:
            return Check("canary", "fail", "JEV behaviour changed on the golden jobs: " + body
                         + (f"; {model_note}" if model_note else "")
                         + (f". The rules also changed ({', '.join(changed)}); the model change is not explained by them."
                            if changed and model_note else ""),
                         worst_shift, observed=observed, threshold=thr)
        return Check("canary", "warn", f"rules changed since baseline ({', '.join(changed)}); {len(flips)} flips: {body}."
                     + hint, worst_shift, observed=observed, threshold=thr)
    if errors:
        return Check("canary", "warn", f"{len(errors)} golden job call(s) failed: {', '.join(errors)}.", worst_shift,
                     threshold=thr)
    return Check("canary", "ok", f"{len(rows)} golden jobs gave the same decisions (largest shift {worst_shift:.2f}).",
                 worst_shift, threshold=thr)


def model_check(models: list[str], previous: str | None) -> Check:
    now = ", ".join(models) if models else ""
    if not now:
        return Check("jev_model", "ok", "No JEV answers in this run.", None, observed=None, threshold=previous)
    if previous and now != previous:
        return Check("jev_model", "warn", f"The JEV model changed from {previous} to {now}. Look at the canary.",
                     None, observed=now, threshold=previous)
    return Check("jev_model", "ok", f"JEV model {now}.", None, observed=now, threshold=previous)


def _p(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def cost(jobs: list[dict], history: dict[str, list[float]], t: dict[str, float]) -> list[Check]:
    lat = [float(j["jev_latency_ms"]) for j in jobs if _fit(j.get("jev_latency_ms")) is not None]
    tok = [float(j["jev_input_tokens"]) for j in jobs if _fit(j.get("jev_input_tokens")) is not None]
    out: list[Check] = []
    ratio = t["cost_ratio_warn"]
    if lat:
        p50, p95 = _p(lat, 0.5), _p(lat, 0.95)
        base = statistics.median(history["latency_p95"]) if history.get("latency_p95") else None
        sev: Severity = "warn" if base and p95 > ratio * base else "ok"
        out.append(Check("latency_p95", sev, f"Per job: p50 {p50 / 1000:.1f} s, p95 {p95 / 1000:.1f} s"
                         + (f"; recent runs p95 {base / 1000:.1f} s." if base else "."),
                         p95, observed=f"p50 {p50:.0f} ms", threshold=f"<= {ratio:g} x recent p95"))
    if tok:
        mean = statistics.mean(tok)
        base = statistics.median(history["tokens_per_job"]) if history.get("tokens_per_job") else None
        sev = "warn" if base and mean > ratio * base else "ok"
        out.append(Check("tokens_per_job", sev, f"{mean:.0f} input tokens per job, {sum(tok):.0f} in the run"
                         + (f"; recent runs {base:.0f} per job." if base else "."),
                         mean, observed=f"{sum(tok):.0f} total", threshold=f"<= {ratio:g} x recent"))
    return out


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def save(conn: sqlite3.Connection, run_id: str, checks: list[Check], flags: list[Flag], scored_refs: set[str]) -> None:
    """Replace this run's checks. A re-scored job loses its old flags and gets the new ones."""
    now = _now()
    with conn:
        conn.execute("DELETE FROM run_checks WHERE run_id = ?", (run_id,))
        conn.executemany(
            'INSERT INTO run_checks (run_id, "check", severity, value, observed, threshold, detail, created_at) '
            "VALUES (?,?,?,?,?,?,?,?)",
            [(run_id, c.check, c.severity, c.value, c.observed, c.threshold, c.detail, now) for c in checks])
        refs = sorted(scored_refs | {f.ref_id for f in flags})
        for i in range(0, len(refs), 500):
            part = refs[i:i + 500]
            conn.execute(f"DELETE FROM job_flags WHERE ref_id IN ({','.join('?' * len(part))})", part)
        conn.executemany("INSERT OR REPLACE INTO job_flags VALUES (?,?,?,?,?)",
                         [(f.ref_id, f.flag, run_id, f.detail, now) for f in flags])


def history(conn: sqlite3.Connection, run_id: str, check: str, n: int = 5) -> list[sqlite3.Row]:
    """The same check in the n runs checked before this one. created_at has microseconds; run ids do not."""
    return conn.execute(
        'SELECT * FROM run_checks WHERE "check" = ? AND run_id != ? ORDER BY created_at DESC LIMIT ?',
        (check, run_id, n)).fetchall()


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _pack_file(name: str) -> tuple[Path | None, bool]:
    if (PACK_DIR / name).exists():
        return PACK_DIR / name, False
    if (ARCHIVE_DIR / name).exists():
        return ARCHIVE_DIR / name, True
    hits = sorted(ARCHIVE_DIR.glob(f"{Path(name).stem}_*.json"))
    return (hits[-1], True) if hits else (None, False)


def golden_jobs(conn: sqlite3.Connection) -> list[dict]:
    """The golden ads, as pack rows, from the database. Missing ads are left out."""
    from pipeline import _pack_row

    golden = _read_json(GOLDEN) or {}
    out = []
    for g in golden.get("jobs", []):
        row = conn.execute("SELECT * FROM jobs WHERE ref_id = ? LIMIT 1", (str(g["ref_id"]),)).fetchone()
        if row:
            d = dict(row)
            d["metadata"] = json.loads(d.get("metadata_json") or "{}")
            out.append(_pack_row(d))
    return out


def run_canary(jobs: list[dict], run_id: str = "", db_path: str | Path | None = None) -> list[dict]:
    """Score the golden jobs in a child process, like the pack scorer. Its calls go to jev_calls as "canary"."""
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "in.json", Path(tmp) / "out.json"
        src.write_text(json.dumps(jobs), encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "jev_scorer.py"), "--canary", str(src), str(dst)],
                              cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                              errors="replace",
                              env={**os.environ, "PYTHONUNBUFFERED": "1", "JEV_RUN_ID": run_id,
                                   **({"JOB_DB_PATH": str(db_path)} if db_path else {})})
        if done.returncode:
            from run_log import redact
            tail = " | ".join((done.stderr or "").strip().splitlines()[-3:])
            print(redact(f"[run {run_id}] canary scorer exit {done.returncode}: {tail}"))
            return []
        return _read_json(dst) or []


def baseline_path(db_path: str | Path) -> Path:
    return Path(db_path).resolve().parent / "canary_baseline.json"


def _fingerprint() -> dict[str, str] | None:
    try:
        import jev_scorer as js
        return js.rules_fingerprint()
    except Exception:  # noqa: BLE001 - the canary then reads as rules unknown, never as a crash
        return None


def write_baseline(path: Path, rows: list[dict], run_id: str, fingerprint: dict[str, str] | None) -> None:
    """Record the golden decisions, the answers, the model and the rules they came from."""
    path.write_text(json.dumps({str(r["ref_id"]): {
        "decision": r.get("JEV_DECISION"), "answers": json.loads(r.get("jev_answers") or "{}"),
        "model": r.get("jev_model"), "fingerprint": fingerprint, "recorded_run": run_id,
        "recorded_at": _now()} for r in rows if not r.get("error")}, indent=1), encoding="utf-8")


def rebaseline_canary(db_path: str | Path) -> Path:
    """Score the golden jobs now and replace the baseline. The old file moves to canary_baseline.json.bak."""
    import jev_scorer as js

    conn = connect(db_path)
    try:
        golden = golden_jobs(conn)
    finally:
        conn.close()
    if not golden:
        raise SystemExit("No golden job is in the database. Nothing to record.")
    run_id = "rebaseline_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    rows = run_canary(golden, run_id, db_path)
    if not rows or any(r.get("error") for r in rows):
        raise SystemExit("The canary did not finish for every golden job. The baseline is unchanged.")
    path = baseline_path(db_path)
    if path.exists():
        shutil.copyfile(path, path.with_name(path.name + ".bak"))
    write_baseline(path, rows, run_id, js.rules_fingerprint())
    return path


def evaluate(run, db_path: str | Path, canary_on: bool = True) -> Severity:
    """Collect the facts for one run, run every check, store the rows. Returns the worst severity."""
    t = thresholds()
    conn = connect(db_path)
    try:
        d = run.detail or {}
        streams = d.get("streams") or {}
        logs = {}
        for name, card in streams.items():
            p = ROOT / card["log"] if card.get("log") else None
            logs[name] = p.read_text(encoding="utf-8", errors="replace") if p and p.exists() else ""
        checks: list[Check] = [run_outcome(run.state, d.get("failed_step"), run.error)]
        if "packs" in d:
            checks.append(pack_scope(d, getattr(run, "options", None) or {}))
        if streams:
            checks.append(board_input(logs, {n: c.get("state", "") for n, c in streams.items()}))

        packs: dict[str, int] = {}
        archived: set[str] = set()
        pack_desc: dict[str, str] = {}
        for name in d.get("packs") or []:
            path, is_old = _pack_file(name)
            rows = _read_json(path) if path else None
            rows = rows if isinstance(rows, list) else []
            packs[name] = len(rows)
            if is_old:
                archived.add(name)
            pack_desc.update({str(r.get("ref_id")): r.get("description") or "" for r in rows})
        if "packs" in d:
            db_desc = {}
            known_cut: set[str] = set()
            refs = list(pack_desc)
            for i in range(0, len(refs), 500):
                part = refs[i:i + 500]
                for r in conn.execute(f"SELECT ref_id, description, json_valid(metadata_json) AND json_extract("
                                      f"metadata_json, '$.{CUT_KEY}') IS NOT NULL AS cut FROM jobs "
                                      f"WHERE ref_id IN ({','.join('?' * len(part))})", part):
                    db_desc[str(r["ref_id"])] = r["description"] or ""
                    if r["cut"]:
                        known_cut.add(str(r["ref_id"]))
            checks += descriptions(pack_desc, db_desc, t, known_cut=frozenset(known_cut))

        stats = {n: s for n in packs if (s := _read_json(STATS_DIR / f"{Path(n).stem}.json"))}
        if "packs" in d:
            checks += process_trace(packs, stats, archived, (d.get("scoring") or {}).get("imported_jobs"), run.error)
        if streams or stats:
            checks.append(one_database(db_path, logs, stats))
        if stats:
            checks.append(scores_in_register(conn, run.run_id))
        jobs = [j for s in stats.values() for j in s.get("jobs", [])]
        flags: list[Flag] = []
        if stats:
            checks.append(jev_errors(stats))
            fit_hist = [r["value"] for r in history(conn, run.run_id, "drift_fit") if r["value"] is not None]
            checks += drift(jobs, fit_hist, t)
            flags, review = review_flags(jobs, t)
            checks += review
            hist = {k: [r["value"] for r in history(conn, run.run_id, k) if r["value"] is not None]
                    for k in ("latency_p95", "tokens_per_job")}
            checks += cost(jobs, hist, t)

        rows: list[dict] = []
        if canary_on and run.state == "done":
            golden = golden_jobs(conn)
            rows = run_canary(golden, run.run_id, db_path) if golden else []
            bpath = baseline_path(db_path)
            base = _read_json(bpath) or {}
            fingerprint = _fingerprint()
            checks.append(canary(rows, base, t, fingerprint))
            if rows and not base:
                write_baseline(bpath, rows, run.run_id, fingerprint)
        models = {m for s in stats.values() for m in s.get("models", [])} | {r["jev_model"] for r in rows if r.get("jev_model")}
        if stats or rows:
            prev = next((r["observed"] for r in history(conn, run.run_id, "jev_model") if r["observed"]), None)
            checks.append(model_check(sorted(models), prev))

        save(conn, run.run_id, checks, flags, {str(j.get("ref_id")) for j in jobs})
        return rollup((c.severity for c in checks), run.state) or "ok"
    finally:
        conn.close()


_DB_LINE = re.compile(r"^Database: (.+?)\s*$", re.M)


def _same_file(a: str | Path, b: str | Path) -> bool:
    norm = lambda p: os.path.normcase(os.path.abspath(str(p)))  # noqa: E731 - Windows paths ignore case
    return norm(a) == norm(b)


def one_database(db_path: str | Path, card_logs: dict[str, str], stats: dict[str, dict]) -> Check:
    """Fail when a card scraped into, or a pack was imported into, a file that is not the run's database."""
    other = []
    for card, text in card_logs.items():
        for used in _DB_LINE.findall(text or ""):
            if not _same_file(used, db_path):
                other.append(f"{card} scraped into {used}")
    for name, s in stats.items():
        used = s.get("imported_db")
        if used and not _same_file(used, db_path):
            other.append(f"{name} imported into {used}")
    if other:
        return Check("one_database", "fail",
                     f"The run used {db_path}, but " + "; ".join(sorted(set(other))) +
                     ". Rows in that other file are never packed or shown.", len(other), threshold="0")
    return Check("one_database", "ok", f"Every scrape and import wrote to {db_path}.", 0, threshold="0")


def scores_in_register(conn: sqlite3.Connection, run_id: str) -> Check:
    """Scores made but not written to jobs: a job JEV answered for in this run has no JEV decision in the register."""
    try:
        scored = sorted({str(r[0]) for r in conn.execute(
            "SELECT DISTINCT ref_id FROM jev_calls WHERE run_id = ? AND call_kind != 'canary' "
            "AND COALESCE(error_category, '') = ''", (run_id,))})
    except sqlite3.OperationalError:
        scored = []
    if not scored:
        return Check("scores_in_register", "ok", "No JEV scores are stored for this run.", 0, threshold="0 missing")
    landed: set[str] = set()
    for i in range(0, len(scored), 500):
        part = scored[i:i + 500]
        for ref, status, decision in conn.execute(
                f"SELECT ref_id, status, CASE WHEN json_valid(metadata_json) THEN json_extract(metadata_json, '$.jev_decision') END "
                f"FROM jobs WHERE ref_id IN ({','.join('?' * len(part))})", part):
            if decision or status_blocks_score_write(status or ""):
                landed.add(str(ref))
    missing = len(scored) - len(landed)
    if missing:
        return Check("scores_in_register", "fail",
                     f"JEV scored {len(scored)} jobs in this run, but {missing} of them have no JEV decision in the job "
                     f"register of this database. The scores were made and not written to jobs. Recover them without "
                     f"calling JEV again: python pipeline.py recover-scores --run {run_id}",
                     missing, observed=str(len(landed)), threshold=f"= {len(scored)}")
    return Check("scores_in_register", "ok", f"All {len(scored)} jobs JEV scored in this run have their decision in the register.",
                 0, observed=str(len(landed)), threshold=f"= {len(scored)}")


def jd_missing(conn: sqlite3.Connection) -> Check:
    """Ads saved with no usable description. warn while any is left; the detail says how many still get retried."""
    s = jd_summary(conn)
    if not s["missing"]:
        return Check("jd_missing", "ok", "Every ad has a description.", 0, threshold="0")
    by_source = ", ".join(f"{k} {v}" for k, v in sorted(s["by_source"].items(), key=lambda kv: -kv[1]))
    why = ", ".join(f"{k} x{v}" for k, v in sorted(s["by_error"].items(), key=lambda kv: -kv[1])[:4]) or "no error recorded yet"
    return Check("jd_missing", "warn",
                 f"{s['missing']} ad(s) have no description ({by_source}). {s['pending']} are tried again in the next scrape session "
                 f"(python job_scraper.py --refetch-missing-jd); {s['gave_up']} gave up after {MAX_JD_ATTEMPTS} attempts or have no way to be "
                 f"fetched. Last errors: {why}. JEV marks them unknown, so they need a manual look.",
                 float(s["missing"]), observed=f"pending {s['pending']}, gave up {s['gave_up']}", threshold="0")


def integrity(db_path: str | Path, root: Path = ROOT) -> list[Check]:
    """Checks on the database the API reads now, not on one run. The dashboard shows every warn and fail.

    stray_database       another jobs.sqlite in the repo folder: a writer that ignores JOB_DB_PATH used it
    run_history_missing  scored packs on disk from runs this database has no row for: it was replaced or never used
    scores_in_register   the latest finished run's scores are not in jobs
    jd_missing           ads with no usable description: warn while the re-fetch still tries, warn with the count that gave up
    """
    out: list[Check] = []
    db_path = Path(db_path)
    strays = []
    for cand in (root / "database" / "jobs.sqlite", root / "data" / "jobs.sqlite"):
        if cand.exists() and not _same_file(cand, db_path):
            try:
                c = connect_uri(cand, read_only=True)
                n = c.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
                c.close()
            except sqlite3.Error:
                n = "?"
            when = datetime.fromtimestamp(cand.stat().st_mtime).strftime("%d %b %Y %H:%M")
            strays.append(f"{cand} ({n} jobs, last written {when})")
    if strays:
        out.append(Check("stray_database", "warn",
                         f"This app reads {db_path}, but another jobs database exists: " + "; ".join(strays) +
                         ". Scrapers before the one-database fix wrote new jobs there. After recovery, move it out of the repo folder.",
                         len(strays), threshold="0"))
    else:
        out.append(Check("stray_database", "ok", f"Only one jobs database: {db_path}.", 0, threshold="0"))

    conn = connect_uri(db_path, read_only=True) if db_path.exists() else None
    try:
        known: set[str] = set()
        latest_done = None
        if conn is not None:
            try:
                known = {r[0] for r in conn.execute("SELECT run_id FROM pipeline_runs")}
                row = conn.execute("SELECT run_id FROM pipeline_runs WHERE state = 'done' ORDER BY started_at DESC LIMIT 1").fetchone()
                latest_done = row[0] if row else None
            except sqlite3.OperationalError:
                pass
        stats_dir = root / "exports" / "packs" / "STATS"
        on_disk = {m.group(1) for p in stats_dir.glob("run_*_s*.json") if (m := re.match(r"run_(.+?)_s\d+_n\d+$", p.stem))}
        lost = sorted(on_disk - known)
        if lost:
            out.append(Check("run_history_missing", "fail",
                             f"Scored packs exist for {len(lost)} run(s) this database has no record of: {', '.join(lost[-5:])}. "
                             "The database was replaced after those runs, or they wrote to another file. Their JEV scores are "
                             "not in this register. Recover: python pipeline.py recover-scores --run <run_id> --from-db <old jobs.sqlite>",
                             len(lost), threshold="0"))
        else:
            out.append(Check("run_history_missing", "ok", "Every scored run on disk is in this database.", 0, threshold="0"))
        if conn is not None and latest_done:
            out.append(scores_in_register(conn, latest_done))
        if conn is not None:
            out.append(jd_missing(conn))
    finally:
        if conn is not None:
            conn.close()
    return out


def read_checks(conn: sqlite3.Connection, run_id: str) -> list[dict]:
    try:
        rows = conn.execute('SELECT * FROM run_checks WHERE run_id = ? ORDER BY "check"', (run_id,)).fetchall()
    except sqlite3.OperationalError:
        return []
    return [dict(r) for r in rows]


def summaries(conn: sqlite3.Connection, run_ids: list[str]) -> dict[str, dict[str, int]]:
    if not run_ids:
        return {}
    try:
        rows = conn.execute(
            f"SELECT run_id, severity, COUNT(*) AS n FROM run_checks WHERE run_id IN ({','.join('?' * len(run_ids))}) "
            "GROUP BY run_id, severity", run_ids).fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        out.setdefault(r[0], {})[r[1]] = r[2]
    return out


def runs_with_outcome(conn: sqlite3.Connection, run_ids: list[str]) -> set[str]:
    """Runs whose run_outcome row is stored. Runs checked before run_outcome existed have none."""
    if not run_ids:
        return set()
    try:
        rows = conn.execute(f"SELECT DISTINCT run_id FROM run_checks WHERE \"check\" = 'run_outcome' AND run_id IN "
                            f"({','.join('?' * len(run_ids))})", run_ids).fetchall()
    except sqlite3.OperationalError:
        return set()
    return {r[0] for r in rows}


def latest_checked_run(conn: sqlite3.Connection) -> str | None:
    try:
        row = conn.execute("SELECT run_id FROM run_checks ORDER BY created_at DESC LIMIT 1").fetchone()
    except sqlite3.OperationalError:
        return None
    return row[0] if row else None


def flags_for(conn: sqlite3.Connection, refs: list[str]) -> dict[str, list[dict]]:
    if not refs:
        return {}
    try:
        rows = conn.execute(
            f"SELECT ref_id, flag, run_id, detail FROM job_flags WHERE ref_id IN ({','.join('?' * len(refs))}) "
            "ORDER BY flag", refs).fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(str(r[0]), []).append({"flag": r[1], "run_id": r[2], "detail": r[3]})
    return out


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Run health tools.")
    parser.add_argument("--rebaseline-canary", action="store_true",
                        help="Score the golden jobs now (about 12 JEV calls) and record them as the new canary baseline.")
    parser.add_argument("--db", help="The jobs database (default: JOB_DB_PATH or database/jobs.sqlite).")
    args = parser.parse_args(argv)
    if not args.rebaseline_canary:
        parser.print_help()
        return 2
    from job_db import load_local_env, resolve_db_path
    load_local_env()
    path = rebaseline_canary(resolve_db_path(args.db))
    print(f"Canary baseline recorded: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
