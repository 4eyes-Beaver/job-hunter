"""DEMO: screenshots and checks of run health in the UI. Needs seed_health.py first.
Every claim is read back from the page."""
import re
import sys
from playwright.sync_api import expect, sync_playwright

UI, SHOTS = "http://localhost:5180", "/workspace/ui_build/shots"
results = []


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def open_run(pg, suffix):
    pg.goto(f"{UI}/runs")
    btn = pg.get_by_test_id("run-history-open").filter(has_text=re.compile(suffix + "$"))
    btn.click()
    expect(pg.get_by_test_id("run-panel").locator("h2")).to_have_text(re.compile(suffix + "$"))
    expect(pg.get_by_test_id("run-health")).not_to_have_attribute("data-health", "none", timeout=10000)
    return pg.get_by_test_id("run-health")


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1800})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    h = open_run(pg, "_demohe")
    ok("healthy run: health ok", h.get_attribute("data-health") == "ok", pg.get_by_test_id("run-health-summary").inner_text())
    pg.get_by_test_id("run-health-all").click()
    ok("healthy run: show all lists every check", pg.get_by_test_id("health-item").count() >= 15, str(pg.get_by_test_id("health-item").count()))
    h.scroll_into_view_if_needed(); pg.screenshot(path=f"{SHOTS}/17-health-healthy-run.png", full_page=True)

    h = open_run(pg, "_demowa")
    ok("warning run: health warn", h.get_attribute("data-health") == "warn", pg.get_by_test_id("run-health-summary").inner_text())
    items = pg.get_by_test_id("health-item")
    names = [items.nth(i).get_attribute("data-check") for i in range(items.count())]
    ok("warning run lists the board, cap and accept-rate warnings", {"input_boards", "input_truncated", "drift_accept_rate"} <= set(names), str(names))
    txt = h.inner_text()
    ok("warning text names Seek 0 cards and the Glassdoor 403", "Seek (ANZSCO 224712): 0 cards" in txt and "Glassdoor (ANZSCO 224712): HTTP 403" in txt)
    ok("warning shows what to do", "What to do:" in txt)
    h.screenshot(path=f"{SHOTS}/18-health-warning-run.png")

    h = open_run(pg, "_democa")
    ok("failed canary: health fail", h.get_attribute("data-health") == "fail")
    canary = pg.locator('[data-testid="health-item"][data-check="canary"]')
    ok("failed canary item is red and says JEV behaviour changed",
       canary.get_attribute("data-severity") == "fail" and "JEV behaviour changed" in canary.inner_text())
    dot = pg.get_by_test_id("run-health-dot")
    red = dot.locator("span").first.get_attribute("class") or ""
    ok("shell dot is red with words", dot.get_attribute("data-health") == "fail" and "bg-fail" in red and "checks failed" in dot.inner_text(), dot.inner_text())
    pg.screenshot(path=f"{SHOTS}/19-health-failed-canary.png")
    row = pg.get_by_test_id("run-history").locator("tr", has_text="_democa")
    ok("history shows the failed health", "Checks failed" in row.inner_text())

    pg.goto(f"{UI}/register?view=all&q=4479471821")
    badge = pg.get_by_test_id("job-flag-badge")
    expect(badge).to_be_visible(timeout=10000)
    ok("register row has the review badge", badge.inner_text().strip().endswith("Review") and "Near threshold, review" in (badge.get_attribute("aria-label") or ""), badge.get_attribute("aria-label"))
    pg.get_by_test_id("register-row").first.click()
    flags = pg.get_by_test_id("drawer-flags")
    expect(flags).to_be_visible()
    ok("drawer explains the flag", "anzsco_t6 0.58" in flags.inner_text(), flags.inner_text())
    pg.screenshot(path=f"{SHOTS}/20-register-review-badge.png")
    ok("no page errors", not errors, "; ".join(errors))
    b.close()
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
