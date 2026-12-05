"""Screenshots of the two REAL live runs (TypeSafe JEV, canary on). Reads every claim back from the page."""
import re
from playwright.sync_api import expect, sync_playwright

UI, SHOTS = "http://localhost:5180", "/workspace/ui_build/shots"
RUN1, RUN2 = "20261025_002715_750b", "20261025_002817_0ff2"
results = []


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def open_run(pg, run_id):
    pg.goto(f"{UI}/runs")
    pg.get_by_test_id("run-history-open").filter(has_text=re.compile(run_id[-4:] + "$")).click()
    expect(pg.get_by_test_id("run-panel").locator("h2")).to_have_text(re.compile(run_id[-4:] + "$"))
    expect(pg.get_by_test_id("run-health")).not_to_have_attribute("data-health", "none", timeout=10000)
    return pg.get_by_test_id("run-health")


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 1900})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    h = open_run(pg, RUN2)
    ok("run 2 health is warn", h.get_attribute("data-health") == "warn", pg.get_by_test_id("run-health-summary").inner_text())
    pg.get_by_test_id("run-health-all").click()
    items = pg.get_by_test_id("health-item")
    sev = {items.nth(i).get_attribute("data-check"): items.nth(i).get_attribute("data-severity") for i in range(items.count())}
    ok("run 2 lists 16 checks", len(sev) == 16, str(len(sev)))
    ok("canary ok on the page", sev.get("canary") == "ok")
    canary = pg.locator('[data-testid="health-item"][data-check="canary"]').inner_text()
    ok("canary text: same decisions", "6 golden jobs gave the same decisions" in canary, canary.replace("\n", " ")[:120])
    ok("no JEV call failed", sev.get("jev_errors") == "ok")
    txt = h.inner_text()
    ok("latency and tokens shown", "p95 0.2 s" in txt and "54608" in txt.replace(",", ""))
    ok("model jev-1.14.0 shown", "jev-1.14.0" in txt)
    pg.screenshot(path=f"{SHOTS}/21-live-run-health.png", full_page=True)

    h = open_run(pg, RUN1)
    ok("run 1 health is fail (short ads)", h.get_attribute("data-health") == "fail", pg.get_by_test_id("run-health-summary").inner_text())
    pg.get_by_test_id("run-health-all").click()
    ok("run 1 canary recorded the baseline", "Baseline recorded from 6 golden jobs" in h.inner_text())
    pg.screenshot(path=f"{SHOTS}/22-live-run-baseline.png", full_page=True)

    ok("no page errors", not errors, "; ".join(errors))
    b.close()
print(f"{sum(results)}/{len(results)} passed")
