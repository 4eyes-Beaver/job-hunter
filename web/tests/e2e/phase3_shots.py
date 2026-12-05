"""Phase 3: the Why column and the drawer reason, the History table (two-way sort, J/K, pager),
Analytics impact tiles and the follow-up record, and the New run drawer. Every claim is read back from
the page and from the API. Runs against its own API and Vite on a copy of the demo database. It starts
no run and makes no JEV call.

  JOB_UI=http://localhost:5190 JOB_API=http://127.0.0.1:8020 SHOTS=/tmp/e2e python tests/e2e/phase3_shots.py
"""
import json
import os
import urllib.parse
import urllib.request
from datetime import date, timedelta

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


def shot(pg, name):
    os.makedirs(SHOTS, exist_ok=True)
    pg.screenshot(path=os.path.join(SHOTS, name))


def tracker_row(ref):
    return next(t for t in api("/api/analytics")["tracker"] if t["ref_id"] == ref)


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1600, "height": 1000}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    rows = [r for r in api("/api/jobs/v2", view="all", limit=200)["rows"] if r.get("jev_reason")]
    r = rows[0]
    pg.goto(f"{UI}/register?view=all&q={r['ref_id']}")
    row = pg.locator(f"[data-testid=register-row][data-ref='{r['ref_id']}']")
    expect(row).to_have_count(1, timeout=15000)
    why = row.get_by_test_id("row-why")
    ok("the Why cell shows the start of the JEV reason", why.count() == 1 and why.inner_text().rstrip("…")[:20] in r["jev_reason"],
       why.inner_text() if why.count() else "no cell")
    ok("the Why cell keeps the full reason as its title", why.get_attribute("title") == r["jev_reason"])
    pg.keyboard.press("j")
    pg.keyboard.press("Enter")
    reason = pg.get_by_test_id("drawer-reason")
    expect(reason).to_be_visible(timeout=5000)
    ok("the drawer gives the full reason", r["jev_reason"] in reason.inner_text())
    shot(pg, "p3-register-why.png")
    pg.keyboard.press("Escape")

    pg.goto(f"{UI}/history")
    table = pg.get_by_test_id("history-table")
    if table.count() == 0:
        expect(table.or_(pg.get_by_test_id("history-empty"))).to_be_visible(timeout=15000)
    if pg.get_by_test_id("history-table").count():
        head = pg.get_by_test_id("history-sort-fit")
        head.click()
        th = pg.locator("th").filter(has=head)
        first = th.get_attribute("aria-sort")
        head.click()
        second = th.get_attribute("aria-sort")
        ok("a second click on a header turns the sort round", {first, second} == {"ascending", "descending"}, f"{first} -> {second}")
        ok("the pager shows the range", "of" in pg.get_by_test_id("history-page-range").inner_text())
        pg.locator("body").click(position={"x": 5, "y": 5})
        pg.keyboard.press("j")
        pg.keyboard.press("j")
        focused = pg.evaluate("document.activeElement?.dataset?.testid ?? ''")
        ok("J moves the focus to a call row", focused == "history-row", focused)
        shot(pg, "p3-history.png")
    else:
        ok("History has no stored calls in this database (sort, J/K and pager not checked)", True)

    imp = api("/api/analytics")["impact"]
    pg.goto(f"{UI}/analytics")
    expect(pg.get_by_test_id("impact")).to_be_visible(timeout=15000)
    rr = pg.get_by_test_id("impact-reply-rate").inner_text()
    want = "–" if imp["reply_rate"] is None else f"{round(imp['reply_rate'] * 100)}%"
    ok("reply rate tile matches the API", want in rr and f"{imp['replied']} of {imp['applied']}" in rr, rr.replace("\n", " | "))
    ja = pg.get_by_test_id("impact-jev-agreement").inner_text()
    a = imp["jev_agreement"]
    ok("JEV agreement tile matches the API", f"{a['agree']} of {a['n']}" in ja and f"{a['accept_but_passed']} accepts you passed" in ja, ja.replace("\n", " | "))
    ok("days to decision tile matches the API", str(imp["days_to_decision_median"] if imp["days_to_decision_median"] is not None else "–")
       in pg.get_by_test_id("impact-days-to-decision").inner_text())
    ok("the funnel interview count is the impact interview count", api("/api/analytics")["funnel"]["interview"] == imp["interviews"])
    shot(pg, "p3-analytics-impact.png")

    t = next(t for t in api("/api/analytics")["tracker"] if t["status"] == "Applied")
    cell = pg.locator("tr").filter(has_text=t["title"]).first.get_by_test_id("tracker-follow-up")
    cell.scroll_into_view_if_needed()
    soon = (date.today() + timedelta(days=3)).isoformat()
    cell.get_by_test_id("tracker-follow-up-on").fill(soon)
    pg.wait_for_timeout(800)
    ok("the date is stored", tracker_row(t["ref_id"])["follow_up_on"] == soon, str(tracker_row(t["ref_id"])["follow_up_on"]))
    cell.get_by_test_id("tracker-follow-up-note").fill("Call the recruiter")
    cell.get_by_test_id("tracker-follow-up-note").blur()
    pg.wait_for_timeout(800)
    ok("the note is stored when you leave the box", tracker_row(t["ref_id"])["follow_up_note"] == "Call the recruiter")
    cell.get_by_test_id("tracker-followed-up").click()
    expect(cell.get_by_test_id("tracker-followed-up-at")).to_be_visible(timeout=5000)
    after = tracker_row(t["ref_id"])
    nxt = (date.today() + timedelta(days=7)).isoformat()
    ok("Followed up records the time and sets the next date 7 days on", after["followed_up_at"] and after["follow_up_on"] == nxt,
       f"{after['followed_up_at']} {after['follow_up_on']}")
    ok("the status stays Applied", after["status"] == "Applied", after["status"])
    shot(pg, "p3-follow-up.png")

    pg.goto(f"{UI}/runs")
    expect(pg.get_by_test_id("run-new")).to_be_visible(timeout=15000)
    ok("the page shows no run form until you open New run", pg.locator("[data-testid=run-all-form]").count() == 0
       and pg.locator("[data-testid=score-only-form]").count() == 0)
    pg.get_by_test_id("run-new").click()
    drawer = pg.get_by_test_id("run-new-drawer")
    expect(drawer).to_be_visible(timeout=5000)
    ok("the drawer holds Run all and Score only", drawer.get_by_test_id("run-all-form").count() == 1
       and drawer.get_by_test_id("score-only-form").count() == 1)
    shot(pg, "p3-runs-new-run.png")
    pg.keyboard.press("Escape")
    expect(drawer).to_have_count(0, timeout=5000)
    ok("Esc closes the drawer", True)
    pg.get_by_test_id("run-new").click()
    pg.get_by_test_id("run-new-close").click()
    expect(pg.get_by_test_id("run-new-drawer")).to_have_count(0, timeout=5000)
    ok("✕ closes the drawer", True)

    ok("no page errors", not errors, "; ".join(errors[:3]))
    b.close()

print(f"{sum(results)}/{len(results)} PASS")
raise SystemExit(0 if all(results) else 1)
