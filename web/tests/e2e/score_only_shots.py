"""Score only (no scrape) and an interrupted run, against a scratch API whose JEV scorer is a fake
(no key, one second per job). Every claim is read back from the page and from the API or the scratch
repo. Screenshots 49-53. Never touches :8000/:5173.

  # scratch repo: job_hunter files with jev_scorer.py swapped for the fake in tests/test_run_all.py
  cd /tmp/e2e_repo && JOB_DB_PATH=/tmp/e2e_app.sqlite TYPESAFE_API_KEY=fake-key uvicorn api:app --port 8020
  JOB_API_URL=http://127.0.0.1:8020 npx vite --port 5181
  JOB_UI=http://localhost:5181 JOB_API=http://127.0.0.1:8020 E2E_REPO=/tmp/e2e_repo python tests/e2e/score_only_shots.py
"""
import json
import os
import sqlite3
import subprocess
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

UI = os.environ.get("JOB_UI", "http://localhost:5181")
API = os.environ.get("JOB_API", "http://127.0.0.1:8020")
REPO = Path(os.environ.get("E2E_REPO", "/tmp/e2e_repo"))
DB = os.environ.get("JOB_DB_PATH", "/tmp/e2e_app.sqlite")
SHOTS = os.environ.get("SHOTS", "/workspace/ui_build/shots")
results = []


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def api(path, **q):
    return json.load(urllib.request.urlopen(f"{API}{path}?" + urllib.parse.urlencode(q, doseq=True)))


def counts():
    with sqlite3.connect(DB) as c:
        return dict(c.execute("SELECT status, COUNT(*) FROM jobs GROUP BY 1"))


def shot(pg, name):
    pg.screenshot(path=f"{SHOTS}/{name}", full_page=True)
    print("shot", name)


before = counts()
preview = api("/api/runs/pack-preview", statuses="New", max_jobs=3)

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1600, "height": 1100}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    pg.goto(f"{UI}/runs")
    pg.get_by_test_id("run-new").click()
    form = pg.get_by_test_id("score-only-form")
    expect(form).to_be_visible(timeout=15000)
    ok("New is ticked by default", pg.get_by_test_id("score-only-status-New").is_checked())
    ok("Apply and Watch are not", not pg.get_by_test_id("score-only-status-Apply").is_checked()
       and not pg.get_by_test_id("score-only-status-Watch").is_checked())
    ok("no locked status is offered", pg.locator("[data-testid=score-only-status-Passed]").count() == 0)
    pg.get_by_test_id("score-only-max-jobs").fill("3")
    want = f"Will pack 3 of {preview['with_status']} New jobs (capped at 3)."
    expect(pg.get_by_test_id("score-only-preview")).to_contain_text(want, timeout=10000)
    ok("the count shown is the API's pack-preview", True, want)
    pg.get_by_test_id("score-only-status-Apply").check()
    two = api("/api/runs/pack-preview", statuses=["New", "Apply"], max_jobs=3)
    expect(pg.get_by_test_id("score-only-preview")).to_contain_text(f"of {two['with_status']} New/Apply jobs", timeout=10000)
    ok("ticking Apply recounts", True, f"{two['with_status']} New/Apply")
    pg.get_by_test_id("score-only-status-Apply").uncheck()
    expect(pg.get_by_test_id("score-only-preview")).to_contain_text(want, timeout=10000)
    shot(pg, "49-score-only-form.png")

    pg.get_by_test_id("score-only-start").click()
    expect(pg.get_by_test_id("run-state")).to_contain_text("Scoring", timeout=20000)
    live = api("/api/runs/live")
    ok("the live run is score only for New, capped at 3",
       live and live["options"].get("statuses") == ["New"] and live["options"].get("categories") == [] and live["options"].get("max_jobs") == 3,
       json.dumps(live and live["options"]))
    expect(pg.get_by_test_id("run-step-skipped")).to_contain_text("Scrape skipped (score only: New)")
    ok("a started run closes the New run drawer", pg.locator("[data-testid=run-new-drawer]").count() == 0)
    pg.get_by_test_id("run-new").click()
    ok("Run all and Score only are disabled while live", pg.get_by_test_id("run-start").is_disabled()
       and pg.get_by_test_id("score-only-start").is_disabled())
    pg.keyboard.press("Escape")
    shot(pg, "50-score-only-live.png")
    run_id = live["run_id"]

    expect(pg.get_by_test_id("run-state")).to_contain_text("Done", timeout=120000)
    r = api(f"/api/runs/{run_id}")
    ok("the run is done with 3 packed", r["state"] == "done" and r["packed_jobs"] == 3, f"packed {r['packed_jobs']}")
    packs = r["packs"]
    ok("its pack moved to exports/packs/OLD", all(not (REPO / "exports/packs" / n).exists() for n in packs)
       and all(any((REPO / "exports/packs/OLD").glob(f"{Path(n).stem}*")) for n in packs), ", ".join(packs))
    after = counts()
    ok("3 New rows left New", before["New"] - after["New"] == 3, f"New {before['New']} -> {after['New']}")
    ok("Apply and Watch untouched", (before.get("Apply"), before.get("Watch")) == (after.get("Apply"), after.get("Watch")))
    with sqlite3.connect(DB) as c:
        calls = dict(c.execute("SELECT call_kind, COUNT(*) FROM jev_calls WHERE run_id = ? GROUP BY 1", (run_id,)))
    ok("JEV calls stored with the run", calls.get("ad") == 3 and calls.get("fit") == 3, json.dumps(calls))
    for _ in range(60):
        checks = {c["check"]: c for c in api(f"/api/runs/{run_id}/checks")["checks"]}
        if "pack_scope" in checks:
            break
        pg.wait_for_timeout(500)
    ok("pack_scope check says score only, New", checks.get("pack_scope", {}).get("observed") == "New"
       and "score only, no scrape" in checks["pack_scope"]["detail"], checks.get("pack_scope", {}).get("detail", ""))
    pg.get_by_test_id("run-health-all").click()
    expect(pg.get_by_text("What the run packed")).to_be_visible()
    hist = pg.get_by_test_id("run-history").locator("tr", has_text=run_id)
    expect(hist).to_contain_text("Score only: New")
    ok("history says Score only: New", True)
    shot(pg, "51-score-only-done.png")

    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    orphan = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + "_dead"
    with sqlite3.connect(DB) as c:
        c.execute("INSERT INTO pipeline_runs VALUES (?,?,?,?,?,?,?,?,?)",
                  (orphan, "exporting", gone.pid, now, now, "", "",
                   json.dumps({"categories": [], "statuses": ["New"], "max_jobs": 2, "limit": 50, "boards": None,
                               "max_queries": 0, "parallel": 3, "db": DB}),
                   json.dumps({"heartbeat_s": 30})))
    pg.goto(f"{UI}/runs")
    expect(pg.get_by_test_id("run-state")).to_contain_text("Failed", timeout=20000)
    r = api(f"/api/runs/{orphan}")
    ok("reading the live run marked it interrupted", (r["state"], r["error"], r["failed_step"])
       == ("failed", "interrupted: the API or process stopped", "exporting"), r["error"])
    expect(pg.get_by_test_id("run-interrupted")).to_be_visible()
    oc = {c["check"]: c for c in api(f"/api/runs/{orphan}/checks")["checks"]}.get("run_outcome", {})
    ok("with a run_outcome fail check", oc.get("severity") == "fail" and "interrupted" in oc.get("detail", ""), oc.get("detail", ""))
    shot(pg, "52-run-interrupted.png")

    pg.get_by_test_id("run-resume").click()
    expect(pg.get_by_test_id("run-state")).to_contain_text("Done", timeout=120000)
    r = api(f"/api/runs/{orphan}")
    ok("Resume finished the interrupted run", r["state"] == "done" and r["packed_jobs"] == 2 and not r["error"],
       f"{r['state']}, packed {r['packed_jobs']}")
    ok("3 + 2 New rows scored in all", before["New"] - counts()["New"] == 5)
    shot(pg, "53-run-resumed.png")

    ok("no page errors", not errors, "; ".join(errors))
    b.close()

print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
