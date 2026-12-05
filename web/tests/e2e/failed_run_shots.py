"""A failed run never reads as passed: run history, the run panel badge and the sidebar dot.
Run with MODE=before against the old API (records what it shows) or MODE=after (asserts the fix).
Screenshots 35-38. Data: the demo database, run 20261024_155641_ac45 (failed at scoring, all stored checks ok)."""
import json
import os
import urllib.request

from playwright.sync_api import expect, sync_playwright

UI, API, SHOTS = "http://localhost:5180", "http://127.0.0.1:8010", "/workspace/ui_build/shots"
RUN = "20261024_155641_ac45"
MODE = os.environ.get("MODE", "after")
results = []


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def api(path):
    return json.load(urllib.request.urlopen(f"{API}{path}"))


def theme(ctx, name):
    ctx.add_init_script(f"""localStorage.setItem('job-ops.settings.v1', JSON.stringify(
      Object.assign(JSON.parse(localStorage.getItem('job-ops.settings.v1') || '{{}}'), {{theme: '{name}'}})))""")


run = api(f"/api/runs/{RUN}")
checks = api(f"/api/runs/{RUN}/checks")
runs = api("/api/runs?limit=20")
failed = [r for r in runs if r["state"] == "failed"]
print(f"API {MODE}: run {RUN} state={run['state']} health={run['health']} checks_fail={run['checks_fail']}; "
      f"checks health={checks['health']} {[(c['check'], c['severity']) for c in checks['checks']]}")
print(f"API {MODE}: failed runs in history {[(r['run_id'], r['health']) for r in failed]}")

with sync_playwright() as p:
    b = p.chromium.launch()
    errors = []
    for name in ("dark", "light"):
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        theme(ctx, name)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{UI}/runs")
        table = pg.get_by_test_id("run-history")
        expect(table).to_be_visible()
        row = table.locator("tr", has=pg.get_by_role("button", name=RUN))
        badge = row.get_by_test_id("run-history-health")
        shown = badge.inner_text().strip()
        looks = [table.locator("tr", has=pg.get_by_role("button", name=r["run_id"])).get_by_test_id("run-history-health")
                 .inner_text().strip().replace("\n", " ") for r in failed]
        print(f"UI {MODE} {name}: history badge for {RUN}: {shown!r}; failed rows show {sorted(set(looks))}")
        if MODE == "after":
            ok(f"{name}: history reads Run failed", shown.endswith("Run failed"), shown)
            ok(f"{name}: no failed run reads passed", looks and not any("passed" in t for t in looks), str(sorted(set(looks))))
        table.screenshot(path=f"{SHOTS}/{'35' if name == 'dark' else '36'}-{MODE}-failed-run-history-{name}.png", animations="disabled")
        row.get_by_role("button", name=RUN).click()
        panel = pg.get_by_test_id("run-health")
        expect(panel).to_be_visible()
        pbadge = pg.get_by_test_id("run-health-badge").inner_text().strip()
        summary = pg.get_by_test_id("run-health-summary").inner_text().strip()
        items = pg.get_by_test_id("health-item")
        names = [items.nth(i).get_attribute("data-check") for i in range(items.count())]
        print(f"UI {MODE} {name}: panel badge {pbadge!r}; summary {summary!r}; items {names}")
        if MODE == "after":
            ok(f"{name}: panel badge reads Run failed", pbadge.endswith("Run failed"), pbadge)
            ok(f"{name}: run_outcome check is listed as failed",
               pg.locator('[data-testid="health-item"][data-check="run_outcome"][data-severity="fail"]').count() == 1)
            ok(f"{name}: summary counts the failure", summary.startswith("1 failed"), summary)
        panel.screenshot(path=f"{SHOTS}/{'37' if name == 'dark' else '38'}-{MODE}-failed-run-panel-{name}.png", animations="disabled")
        if name == "dark":
            dot = pg.get_by_test_id("run-health-dot")
            print(f"UI {MODE}: sidebar dot {dot.inner_text().strip()!r} (newest finished run {api('/api/health/checks')['run_id']})")
            pg.screenshot(path=f"{SHOTS}/39-{MODE}-failed-run-page-dark.png", animations="disabled")
        ctx.close()
    ok("no page errors", not errors, "; ".join(errors))
    b.close()
print(f"{sum(results)}/{len(results)} PASS")
