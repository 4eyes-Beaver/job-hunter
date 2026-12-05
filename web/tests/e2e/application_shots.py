"""Application group: Shift+A sets Applied (with the date), I sets Interview, U undoes both, Pending
review stays locked, Passed moves forward. Every claim is read back from the page and from GET /api/job.
Screenshots 42-48. Runs against its own API and Vite (a copy of the demo database), never :8000/:5173.

  JOB_UI=http://localhost:5181 JOB_API=http://127.0.0.1:8020 python tests/e2e/application_shots.py
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime

from playwright.sync_api import expect, sync_playwright

UI = os.environ.get("JOB_UI", "http://localhost:5181")
API = os.environ.get("JOB_API", "http://127.0.0.1:8020")
SHOTS = os.environ.get("SHOTS", "/workspace/ui_build/shots")
results = []


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def api(path, **q):
    return json.load(urllib.request.urlopen(f"{API}{path}?" + urllib.parse.urlencode(q, doseq=True)))


def job(r):
    return api("/api/job", base_url=r["base_url"], ref_id=r["ref_id"])


def one(status, skip=0):
    rows = api("/api/jobs/v2", status=status, limit=skip + 1)["rows"]
    return rows[skip]


def today():
    d = datetime.now()
    return f"{d.day} {d.strftime('%b')} {d.year}"


def open_row(pg, r):
    pg.goto(f"{UI}/register?view=all&q={r['ref_id']}")
    row = pg.locator(f"[data-testid=register-row][data-ref='{r['ref_id']}']")
    expect(row).to_have_count(1, timeout=15000)
    pg.keyboard.press("j")
    return row


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1600, "height": 1000}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    r = one("Apply")
    ok("start row is Apply with no applied date", job(r)["status"] == "Apply" and not job(r)["applied_at"], r["ref_id"])
    row = open_row(pg, r)
    pg.keyboard.press("Shift+A")
    expect(row).to_have_attribute("data-status", "Applied", timeout=8000)
    j = job(r)
    ok("Shift+A sets Applied (API)", j["status"] == "Applied", j["status"])
    ok("the move stamps applied_at (API)", bool(j["applied_at"]), j["applied_at"])
    short = " ".join(today().split()[:2])
    expect(row.get_by_test_id("row-applied-at")).to_have_text(short)
    ok("the row shows the applied date", row.get_by_test_id("row-applied-at").inner_text() == short, short)
    applied_at = j["applied_at"]

    pg.keyboard.press("Enter")
    expect(pg.get_by_test_id("drawer-applied-at")).to_have_text(f"Applied {today()}")
    ok("the drawer shows Applied with the date", True, pg.get_by_test_id("drawer-applied-at").inner_text())
    expect(pg.get_by_test_id("drawer-group-application")).to_be_visible()
    ok("the drawer has a separate Application group", pg.get_by_test_id("drawer-group-application").get_by_role("button").count() == 3)
    ok("Applied is disabled in the drawer (current status)", pg.get_by_test_id("drawer-set-shift-a").is_disabled())
    ok("drawer buttons carry the Shift keys", pg.get_by_test_id("drawer-set-shift-a").get_attribute("aria-keyshortcuts") == "Shift+A"
       and pg.get_by_test_id("drawer-set-shift-r").get_attribute("aria-keyshortcuts") == "Shift+R")
    pg.get_by_test_id("drawer").screenshot(path=f"{SHOTS}/42-drawer-application-group.png")

    pg.keyboard.press("i")
    expect(row).to_have_attribute("data-status", "Interview", timeout=8000)
    j = job(r)
    ok("I sets Interview without Unlock (API)", j["status"] == "Interview", j["status"])
    ok("Interview keeps the applied date", j["applied_at"] == applied_at, j["applied_at"])
    pg.screenshot(path=f"{SHOTS}/43-register-interview.png")

    pg.keyboard.press("u")
    expect(row).to_have_attribute("data-status", "Applied", timeout=8000)
    j = job(r)
    ok("U undoes Interview back to Applied, date kept", j["status"] == "Applied" and j["applied_at"] == applied_at, str((j["status"], j["applied_at"])))
    pg.keyboard.press("u")
    expect(row).to_have_attribute("data-status", "Apply", timeout=8000)
    j = job(r)
    ok("U undoes Applied back to Apply and clears the date", j["status"] == "Apply" and j["applied_at"] is None, str((j["status"], j["applied_at"])))
    expect(row.get_by_test_id("row-applied-at")).to_have_count(0)
    ok("the row no longer shows a date", True)
    pg.keyboard.press("Escape")

    pr = one("Pending Review")
    row = open_row(pg, pr)
    pg.keyboard.press("Shift+A")
    expect(row).to_have_attribute("data-status", "Applied", timeout=8000)
    ok("Pending review -> Applied in one step (API)", job(pr)["status"] == "Applied", job(pr)["status"])
    pg.keyboard.press("u")
    expect(row).to_have_attribute("data-status", "Pending Review", timeout=8000)
    ok("U puts it back to Pending review", job(pr)["status"] == "Pending Review", job(pr)["status"])
    pg.keyboard.press("Enter")
    expect(pg.get_by_test_id("drawer-lock-note")).to_contain_text("Undo puts it back")
    ok("the drawer does not mark Applied locked", pg.get_by_test_id("drawer-set-shift-a").locator("svg").count() == 0)
    pg.get_by_test_id("drawer").screenshot(path=f"{SHOTS}/44-drawer-pending-review-one-step.png")
    pg.keyboard.press("Escape")

    ps = one("Passed")
    row = open_row(pg, ps)
    pg.keyboard.press("Shift+A")
    expect(row).to_have_attribute("data-status", "Applied", timeout=8000)
    ok("Passed -> Applied without Unlock (API)", job(ps)["status"] == "Applied" and job(ps)["applied_at"], job(ps)["status"])
    pg.keyboard.press("u")
    expect(row).to_have_attribute("data-status", "Passed", timeout=8000)
    ok("U puts it back to Passed and clears the date", job(ps)["status"] == "Passed" and job(ps)["applied_at"] is None)

    pg.goto(f"{UI}/register?view=queue&size=100")
    expect(pg.get_by_test_id("register-row").first).to_be_visible(timeout=15000)
    for st in ("New", "Pending Review"):
        pg.locator(f"[data-testid=register-row][data-status='{st}']").first.get_by_role("checkbox").check()
    bar = pg.get_by_test_id("bulk-bar")
    expect(pg.get_by_test_id("bulk-summary")).to_contain_text("2 selected")
    sel = pg.get_by_test_id("bulk-summary").inner_text()
    ok("two rows selected", "2 selected" in sel, sel)
    expect(pg.get_by_test_id("bulk-group-application")).to_be_visible()
    ok("bulk bar has a separate Application group", pg.get_by_test_id("bulk-group-application").get_by_role("button").count() == 3)
    ok("bulk Applied keeps no row: New and Pending review both move", pg.get_by_test_id("bulk-kept-shift-a").count() == 0)
    bar.screenshot(path=f"{SHOTS}/45-bulk-bar-application-group.png")

    pg.keyboard.press("Escape")
    pg.locator("body").click(position={"x": 5, "y": 5})
    pg.keyboard.press("?")
    ov = pg.get_by_test_id("hotkey-overlay")
    expect(ov).to_contain_text("Shift+A I Shift+R")
    ok("overlay lists Shift+A I Shift+R", "Application: set Applied, Interview, Rejected" in ov.inner_text())
    ov.screenshot(path=f"{SHOTS}/46-hotkey-overlay.png")
    pg.keyboard.press("Escape")
    pg.goto(f"{UI}/settings")
    hk = pg.get_by_role("region", name="Hotkeys")
    expect(hk).to_contain_text("Shift+A I Shift+R")
    expect(pg.get_by_role("region", name="Locks")).to_contain_text("Passed → Applied")
    ok("Settings lists the keys and Passed → Applied", True)
    pg.get_by_role("region", name="Locks").screenshot(path=f"{SHOTS}/47-settings-locks-hotkeys.png")
    hk.screenshot(path=f"{SHOTS}/48-settings-hotkeys.png")

    ok("no page errors", not errors, "; ".join(errors[:3]))
    b.close()

print(f"{sum(results)}/{len(results)} passed")
raise SystemExit(0 if all(results) else 1)
