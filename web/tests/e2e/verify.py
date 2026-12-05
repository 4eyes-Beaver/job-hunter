"""Headless end-to-end check of the job-ops UI against the demo job_hunter API.
Every claim printed here is read back from the page or the API."""
import json, re, sys, time, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright, expect

UI = "http://localhost:5180"
API = "http://127.0.0.1:8010"
SHOTS = "/workspace/ui_build/shots"
results = []

def ok(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else "").replace("\n", " "), flush=True)

def api_job(base_url, ref):
    q = urllib.parse.urlencode({"base_url": base_url, "ref_id": ref})
    return json.load(urllib.request.urlopen(f"{API}/api/job?{q}"))

def row_key(row):
    return row.get_attribute("data-base"), row.get_attribute("data-ref")

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    pg.goto(f"{UI}/register?view=all")
    expect(pg.get_by_test_id("row-range")).to_contain_text("of 841", timeout=15000)
    rr = pg.get_by_test_id("row-range").inner_text()
    ok("register shows all 841 rows paginated", "1–50 of 841" in rr, rr)
    ok("first page renders 50 rows", pg.get_by_test_id("register-row").count() == 50)
    pg.screenshot(path=f"{SHOTS}/01-register-all.png")
    pg.get_by_test_id("page-size").select_option("200")
    expect(pg.get_by_test_id("row-range")).to_contain_text("1–200 of 841")
    pg.get_by_test_id("page-next").click(); pg.get_by_test_id("page-next").click()
    pg.get_by_test_id("page-next").click(); pg.get_by_test_id("page-next").click()
    expect(pg.get_by_test_id("row-range")).to_contain_text("801–841 of 841")
    expect(pg.get_by_test_id("register-row")).to_have_count(41)
    ok("last page at 200/page is 801–841", pg.get_by_test_id("register-row").count() == 41)
    ok("Next is disabled on the last page", pg.get_by_test_id("page-next").is_disabled())

    pg.goto(f"{UI}/register?view=all")
    pg.get_by_test_id("filter-board").click()
    pg.get_by_role("menuitemcheckbox", name=re.compile("^seek")).click()
    pg.keyboard.press("Escape")
    expect(pg.get_by_test_id("filter-chips")).to_contain_text("Board: seek")
    seek = json.load(urllib.request.urlopen(f"{API}/api/facets"))["by_board"]["seek"]
    expect(pg.get_by_test_id("row-range")).to_contain_text(f"of {seek}")
    ok("board filter narrows to seek rows", True, pg.get_by_test_id("row-range").inner_text())
    ok("URL carries the filter", "board=seek" in pg.url and "%5B" not in pg.url, pg.url)
    pg.screenshot(path=f"{SHOTS}/02-filter-seek.png")
    pg.get_by_role("button", name="Remove filter Board: seek").click()
    expect(pg.get_by_test_id("row-range")).to_contain_text("of 841")
    ok("removing the chip restores 841", True)

    pg.goto(f"{UI}/register?view=all&q=a434080f2551a168")
    expect(pg.get_by_test_id("row-range")).to_contain_text("of 1")
    pg.get_by_test_id("register-row").first.click()
    expect(pg.get_by_test_id("drawer")).to_be_visible()
    expect(pg.get_by_test_id("verdict-headline")).to_be_visible()
    head = pg.get_by_test_id("verdict-headline").inner_text()
    ok("drawer shows a readable JEV verdict", re.search(r"core duties met \(needs \d\)", head) is not None, head)
    ok("evidence ladder renders", pg.get_by_test_id("evidence-ladder").count() >= 1)
    pg.screenshot(path=f"{SHOTS}/03-drawer-evidence.png")
    pg.get_by_test_id("tab-history").click()
    expect(pg.get_by_test_id("history-list")).to_be_visible()
    pg.screenshot(path=f"{SHOTS}/03b-drawer-history.png")
    pg.keyboard.press("Escape")
    expect(pg.get_by_test_id("drawer")).to_have_count(0)
    ok("Esc closes the drawer", True)

    pg.goto(f"{UI}/register?sort=status&order=asc")
    expect(pg.get_by_test_id("register-row").first).to_be_visible()
    pg.keyboard.press("j")
    first = pg.get_by_test_id("register-row").first
    base, ref = row_key(first)
    before = api_job(base, ref)["status"]
    pg.keyboard.press("w")
    expect(pg.get_by_test_id("notice").last).to_contain_text("Moved 1 to Watch", timeout=8000)
    after = api_job(base, ref)["status"]
    ok("W key sets Watch on the focused row", before != "Watch" and after == "Watch", f"{before} -> {after}")
    pg.screenshot(path=f"{SHOTS}/04-triage-watch.png")
    pg.keyboard.press("u")
    expect(pg.get_by_test_id("notice").last).to_contain_text("Restored 1", timeout=8000)
    undone = api_job(base, ref)["status"]
    ok("U undoes it (server status restored)", undone == before, f"now {undone}")
    pg.screenshot(path=f"{SHOTS}/05-triage-undo.png")

    pg.goto(f"{UI}/register?view=all&board=efinancialcareers&size=100")
    expect(pg.get_by_test_id("row-range")).to_contain_text("of 62")
    passed = pg.locator("[data-testid=register-row][data-status='Passed']").first
    news = pg.locator("[data-testid=register-row][data-status='New']")
    targets = [passed, news.nth(0), news.nth(1)]
    keys = [row_key(t) for t in targets]
    for t in targets:
        t.get_by_role("checkbox").check()
    expect(pg.get_by_test_id("bulk-summary")).to_contain_text("3 selected")
    summ = pg.get_by_test_id("bulk-summary").inner_text()
    ok("bulk bar predicts 1 locked kept", "1 locked will be kept" in summ, summ)
    pg.screenshot(path=f"{SHOTS}/06-bulk-selected.png")
    pg.get_by_test_id("bulk-set-w").click()
    expect(pg.get_by_test_id("notice").last).to_contain_text("kept locked", timeout=8000)
    note = pg.get_by_test_id("notice").last.inner_text()
    st = [api_job(*k)["status"] for k in keys]
    ok("server kept the Passed row and moved the 2 New rows", st == ["Passed", "Watch", "Watch"], f"{st}; notice: {note}")
    ok("notice reports the kept count", "Moved 2 to Watch" in note and "1 kept locked (Passed)" in note, note)
    pg.screenshot(path=f"{SHOTS}/07-bulk-result.png")
    pg.get_by_test_id("undo").click()
    expect(pg.get_by_test_id("notice").last).to_contain_text("Restored 2", timeout=8000)
    st = [api_job(*k)["status"] for k in keys]
    ok("Undo restores the bulk move", st == ["Passed", "New", "New"], str(st))

    pg.goto(f"{UI}/runs")
    pg.get_by_test_id("run-new").click()
    expect(pg.get_by_test_id("run-start")).to_be_enabled(timeout=10000)
    cats = pg.locator("[data-testid^=run-cat-]")
    for i in range(cats.count()):
        c = cats.nth(i)
        want = c.get_attribute("data-testid") == "run-cat-Bank-only"
        if c.is_checked() != want: c.click()
    pg.get_by_test_id("run-start").click()
    expect(pg.get_by_test_id("live-run-pill")).to_be_visible(timeout=8000)
    ok("live run pill appears while the run is live", True, pg.get_by_test_id("live-run-pill").inner_text())
    ok("Run all is disabled while live", pg.get_by_test_id("run-start").is_disabled(), pg.get_by_test_id("run-start").inner_text())
    pg.screenshot(path=f"{SHOTS}/08-run-live.png")
    expect(pg.get_by_test_id("run-error")).to_be_visible(timeout=90000)
    err = pg.get_by_test_id("run-error").inner_text()
    state = pg.get_by_test_id("run-state").inner_text()
    ok("run fails at scoring with the server's reason", "Failed" in state and "scor" in err.lower(), f"{state} | {err[:160]}")
    expect(pg.get_by_test_id("live-run-pill")).to_have_count(0, timeout=20000)
    ok("live pill clears and Run all re-enables", pg.get_by_test_id("run-start").is_enabled())
    hist = pg.get_by_test_id("run-history").inner_text()
    ok("history lists the failed run", "Failed" in hist)
    pg.screenshot(path=f"{SHOTS}/09-run-failed.png", full_page=True)

    pg.goto(f"{UI}/settings")
    pg.get_by_test_id("theme-light").click()
    ok("theme switch sets html[data-theme=light]", pg.evaluate("document.documentElement.dataset.theme") == "light")
    pg.screenshot(path=f"{SHOTS}/10-light-settings.png")
    pg.goto(f"{UI}/register?view=all&q=a434080f2551a168")
    pg.get_by_test_id("register-row").first.click()
    expect(pg.get_by_test_id("verdict-headline")).to_be_visible()
    ok("light theme persists across reload", pg.evaluate("document.documentElement.dataset.theme") == "light")
    pg.screenshot(path=f"{SHOTS}/11-light-register.png")
    pg.goto(f"{UI}/analytics")
    expect(pg.get_by_test_id("tracker")).to_be_visible(timeout=10000)
    pg.screenshot(path=f"{SHOTS}/12-light-analytics.png", full_page=True)
    pg.goto(f"{UI}/scoring")
    expect(pg.get_by_test_id("preflight")).to_be_visible(timeout=10000)
    ok("scoring preflight explains the missing key", "key" in pg.get_by_test_id("preflight").inner_text().lower(), pg.get_by_test_id("preflight").inner_text()[:160])
    pg.screenshot(path=f"{SHOTS}/13-light-scoring.png", full_page=True)
    pg.goto(f"{UI}/")
    expect(pg.get_by_test_id("kpi").nth(5)).not_to_contain_text("–", timeout=10000)
    expect(pg.get_by_test_id("kpi").nth(3)).not_to_contain_text("–")
    pg.screenshot(path=f"{SHOTS}/14-light-dashboard.png", full_page=True)

    pg.get_by_test_id("theme-dark").click() if pg.get_by_test_id("theme-dark").count() else None
    pg.goto(f"{UI}/settings")
    pg.get_by_test_id("theme-dark").click()
    pg.get_by_test_id("api-base").fill("http://127.0.0.1:9")
    pg.get_by_test_id("api-base-save").click()
    pg.goto(f"{UI}/register")
    expect(pg.get_by_test_id("health-dot")).to_contain_text("not reachable", timeout=15000)
    expect(pg.get_by_test_id("error-retry")).to_be_visible(timeout=15000)
    ok("API down shows an error state with Retry", True, pg.get_by_test_id("health-dot").inner_text())
    pg.screenshot(path=f"{SHOTS}/15-api-down.png")
    pg.goto(f"{UI}/runs")
    expect(pg.get_by_test_id("run-start")).to_be_disabled(timeout=10000)
    ok("Run all is disabled when the API is down", True)
    pg.goto(f"{UI}/settings")
    pg.get_by_test_id("api-base").fill("")
    pg.get_by_test_id("api-base-save").click()

    real = [e for e in errors if "127.0.0.1:9" not in e and "Failed to load resource" not in e]
    ok("no page errors (besides the deliberate dead port)", not real, "; ".join(real[:5]))
    b.close()

failed = [r for r in results if not r[1]]
print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
sys.exit(1 if failed else 0)
