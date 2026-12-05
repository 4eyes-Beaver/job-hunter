"""DEMO ONLY. Write three finished runs with health checks into the demo DB.

The checks are the real run_health.py functions. The inputs are fake where a
real run would need the network: card logs (Seek 0 cards, Glassdoor 403) and the
canary rows. Job answers come from the demo DB (real eval-pack JEV answers).
No scraping, no JEV call. Run from a job_hunter copy whose database is a demo DB: python scripts/demo_seed_health.py --demo-db
"""
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, ".")
import run_health as rh  # noqa: E402

DB = "database/jobs.sqlite"
if "--demo-db" not in sys.argv:
    sys.exit("This writes fake runs into database/jobs.sqlite. Pass --demo-db only on a demo copy.")
T = rh.thresholds()
conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row
rows = conn.execute("SELECT ref_id, description, metadata_json FROM jobs WHERE metadata_json LIKE '%jev_answers%'").fetchall()


def as_job(r, i):
    m = json.loads(r["metadata_json"])
    fit = json.loads(m.get("jev_answers") or "{}").get("fit")
    return {"ref_id": r["ref_id"], "JEV_DECISION": m.get("jev_decision"), "JEV_FAMILY": m.get("jev_family"),
            "FIT_SCORE": round(float(fit) * 25, 1) if fit is not None else "",
            "financial_services_source": m.get("financial_services_source", ""), "jev_model": m.get("jev_model"),
            "jev_input_tokens": 2400 + (i * 37) % 900, "jev_latency_ms": 5200 + (i * 211) % 4000,
            "jev_answers": m.get("jev_answers"), "error_category": ""}


jobs = [as_job(r, i) for i, r in enumerate(rows)]
clean = [j for j in jobs if not rh.review_flags([j], T)[0] and j["JEV_DECISION"] == "reject"]
GOOD_LOG = "[Seek] cards on page: 22\n[Indeed] cards on page: 18\n[LinkedIn] cards on page: 25\n"
BAD_LOG = "[Seek] cards on page: 0\n[Indeed] cards on page: 18\n[Glassdoor] blocked status=403\n"


def stats(js, model="jev-1.14.0"):
    return {"demo.json": {"packed": len(js), "rows": len(js), "scored": len(js), "errors": {},
                          "models": [model], "imported": {"rows": len(js), "updated": len(js)}, "jobs": js}}


def run_checks(run_id, logs, js, desc, canary_rows, baseline, prev_model):
    st = stats(js)
    checks = [rh.board_input(logs, {c: "ok" for c in logs})]
    checks += rh.descriptions(desc, desc, T)
    checks += rh.process_trace({"demo.json": len(js)}, st, {"demo.json"}, None, "")
    checks.append(rh.jev_errors(st))
    fit_hist = [r["value"] for r in rh.history(hc, run_id, "drift_fit") if r["value"] is not None]
    checks += rh.drift(js, fit_hist, T)
    flags, review = rh.review_flags(js, T)
    checks += review
    hist = {k: [r["value"] for r in rh.history(hc, run_id, k) if r["value"] is not None] for k in ("latency_p95", "tokens_per_job")}
    checks += rh.cost(js, hist, T)
    checks.append(rh.canary(canary_rows, baseline, T))
    checks.append(rh.model_check(["jev-1.14.0"], prev_model))
    rh.save(hc, run_id, checks, flags, {j["ref_id"] for j in js})
    return rh.worst(checks), checks, flags


hc = rh.connect(DB)
old = [r[0] for r in conn.execute("SELECT run_id FROM pipeline_runs WHERE run_id LIKE '%\\_demo%' ESCAPE '\\'")]
for rid in old:
    conn.execute("DELETE FROM pipeline_runs WHERE run_id = ?", (rid,))
    conn.execute("DELETE FROM run_checks WHERE run_id = ?", (rid,))
    conn.execute("DELETE FROM job_flags WHERE run_id = ?", (rid,))
conn.commit()
golden = [{"ref_id": r, "JEV_DECISION": d, "jev_model": "jev-1.14.0", "jev_answers": json.dumps({"anzsco_t4": p}), "error": ""}
          for r, d, p in [("7874236da3749361", "accept", 0.81), ("4479471821", "accept", 0.77), ("4479444988", "reject", 0.31),
                          ("4482434187", "reject", 0.28), ("16051b871aead31d", "reject", 0.04), ("1c43ea0234136337", "reject", 0.02)]]
baseline = {g["ref_id"]: {"decision": g["JEV_DECISION"], "answers": json.loads(g["jev_answers"])} for g in golden}
flipped = [dict(g) for g in golden]
flipped[2] = {**flipped[2], "JEV_DECISION": "accept", "jev_answers": json.dumps({"anzsco_t4": 0.66})}

now = datetime.now(timezone.utc).replace(microsecond=0)
plan = [
    ("healthy", now - timedelta(days=2), {"ANZSCO 224712": GOOD_LOG, "Bank-only": GOOD_LOG}, clean[:40],
     {j["ref_id"]: "x" * (900 + 13 * i) for i, j in enumerate(clean[:40])}, golden, None),
    ("warning", now - timedelta(days=1), {"ANZSCO 224712": BAD_LOG, "Bank-only": GOOD_LOG}, jobs,
     {r["ref_id"]: r["description"] or "" for r in rows}, golden, "jev-1.14.0"),
    ("canary", now - timedelta(minutes=20), {"ANZSCO 224712": GOOD_LOG, "Bank-only": GOOD_LOG}, clean[:40],
     {j["ref_id"]: "x" * (900 + 13 * i) for i, j in enumerate(clean[:40])}, flipped, "jev-1.14.0"),
]
for kind, at, logs, js, desc, canary_rows, prev in plan:
    run_id = at.strftime("%Y%m%d_%H%M%S") + f"_demo{kind[:2]}"
    detail = {"demo": True, "promoted_no_reply": 0, "packs": ["demo.json"], "packed_jobs": len(js),
              "streams": {c: {"state": "ok", "attempts": 1, "log": None, "rc": 0, "seconds": 41.0, "new_jobs": 3, "board_failures": []} for c in logs},
              "scoring": {"total": len(js), "scored": len(js), "imported_jobs": len(js)}}
    conn.execute("INSERT OR REPLACE INTO pipeline_runs VALUES (?,?,?,?,?,?,?,?,?)",
                 (run_id, "done", None, at.isoformat(), (at + timedelta(minutes=6)).isoformat(),
                  (at + timedelta(minutes=6)).isoformat(), None,
                  json.dumps({"categories": list(logs), "limit": 50, "parallel": 3, "db": DB, "demo": True}), json.dumps(detail)))
    conn.commit()
    worst, checks, flags = run_checks(run_id, logs, js, desc, canary_rows, None if kind == "healthy" else baseline, prev)
    print(f"DEMO {kind:8} {run_id} health={worst} flags={len(flags)}")
    for c in checks:
        if c.severity != "ok":
            print(f"   {c.severity:4} {c.check}: {c.detail[:150]}")
