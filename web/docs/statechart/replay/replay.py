"""Replay each statechart bug against the real UI (:5180) and the demo API (:8010).
One step per model action. Each check reads what the page or the API shows.
Network slowness or an outage is made with page.route, at the browser's network layer only."""
import json, re, sys, time, urllib.parse, urllib.request
from playwright.sync_api import sync_playwright, expect

import os
UI = os.environ.get("REPLAY_UI", "http://localhost:5180")
API = os.environ.get("REPLAY_API", "http://127.0.0.1:8010")
out = []

def say(bug, reproduced, detail):
    out.append((bug, reproduced, detail))
    print(f"{bug}: {'REPRODUCED' if reproduced else 'not reproduced'} — {detail}", flush=True)

def jget(path):
    return json.load(urllib.request.urlopen(API + path))

def status_of(base, ref):
    return jget("/api/job?" + urllib.parse.urlencode({"base_url": base, "ref_id": ref}))["status"]

def set_status(base, ref, st):
    body = json.dumps({"items": [{"base_url": base, "ref_id": ref}], "status": st, "unlock": "all"}).encode()
    urllib.request.urlopen(urllib.request.Request(API + "/api/status/bulk", body, {"Content-Type": "application/json"}))

def new_rows(n):
    rows = jget(f"/api/jobs/v2?status=New&limit={n}&sort=title")["rows"]
    return [(r["base_url"], r["ref_id"]) for r in rows]

def open_row(pg, base, ref):
    pg.goto(f"{UI}/register?view=all&q={ref}")
    row = pg.locator(f"[data-testid=register-row][data-ref='{ref}'][data-base='{base}']")
    expect(row).to_be_visible(timeout=10000)
    return row

def last_notice(pg, text, timeout=8000):
    expect(pg.get_by_test_id("notice").last).to_contain_text(text, timeout=timeout)
    return pg.get_by_test_id("notice").last.inner_text()

which = set(sys.argv[1:])
want = lambda k: not which or k in which

with sync_playwright() as p:
    b = p.chromium.launch()

    if want("triage-1"):
        ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page()
        base, ref = new_rows(1)[0]
        row = open_row(pg, base, ref); row.click(); pg.keyboard.press("Escape")
        pg.keyboard.press("w")
        last_notice(pg, "Moved 1 to Watch")
        pg.route("**/api/**", lambda r: r.abort())
        pg.keyboard.press("u")
        fail = last_notice(pg, "Undo failed")
        pg.unroute("**/api/**")
        pg.keyboard.press("u")
        again = pg.get_by_test_id("notice").last.inner_text()
        st = status_of(base, ref)
        say("Triage bug 1 (FailedUndoKept)", "Nothing to undo" in again and st == "Watch",
            f"after the failed undo ({' '.join(fail.split())[:70]}), U again says {' '.join(again.split())!r}; server row is {st}")
        set_status(base, ref, "New"); ctx.close()

    if want("triage-2"):
        ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page()
        base, ref = new_rows(2)[1]
        row = open_row(pg, base, ref); row.click(); pg.keyboard.press("Escape")
        pg.keyboard.press("w")
        last_notice(pg, "Moved 1 to Watch")
        held = []
        def hold_first(route):
            if route.request.method == "POST" and not held:
                held.append((route, route.fetch()))
            else:
                route.continue_()
        pg.route("**/api/status/bulk", hold_first)
        pg.keyboard.press("p")
        for _ in range(50):
            if held: break
            pg.wait_for_timeout(100)
        mid = status_of(base, ref)
        pg.keyboard.press("u")
        try:
            last_notice(pg, "Undid", 3000)
        except AssertionError:
            pass
        route, resp = held[0]
        route.fulfill(response=resp)
        pg.wait_for_timeout(2000)
        pg.unroute("**/api/status/bulk")
        pg.keyboard.press("u")
        time.sleep(1.5)
        pg.keyboard.press("u")
        time.sleep(1)
        notes = [" ".join(n.split()) for n in pg.get_by_test_id("notice").all_inner_texts()]
        st = status_of(base, ref)
        say("Triage bug 2 (UndoAllRestores)", st != "New" and any("Nothing to undo" in n for n in notes),
            f"server after P: {mid}; after undoing everything the row is {st} (started New); notices: {notes[-4:]}")
        set_status(base, ref, "New"); ctx.close()

    if want("bulk-2"):
        ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page()
        base, ref = new_rows(3)[2]
        row = open_row(pg, base, ref)
        row.get_by_role("checkbox").check()
        row.click(); pg.keyboard.press("Escape")
        pg.keyboard.press("p")
        last_notice(pg, "Moved 1 to Passed")
        expect(row).to_have_attribute("data-status", "Passed", timeout=8000)
        summ = pg.get_by_test_id("bulk-summary").inner_text()
        pg.get_by_test_id("bulk-set-w").click()
        note = last_notice(pg, "to Watch")
        say("Bulk bug 1 (BulkCountTrue)", "locked will be kept" not in summ and "1 kept locked" in note,
            f"bar said {' '.join(summ.split())!r}; the server then said {' '.join(note.split())!r}")
        set_status(base, ref, "New"); ctx.close()

    def start_run(pg):
        pg.goto(f"{UI}/runs")
        expect(pg.get_by_test_id("run-start")).to_be_enabled(timeout=20000)
        cats = pg.locator("[data-testid^=run-cat-]")
        for i in range(cats.count()):
            c = cats.nth(i)
            w = c.get_attribute("data-testid") == "run-cat-Bank-only"
            if c.is_checked() != w: c.click()

    def wait_idle():
        for _ in range(120):
            if jget("/api/runs/live") is None: return
            time.sleep(1)

    if want("runs-1"):
        wait_idle()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page()
        start_run(pg)
        held = []
        pg.route("**/api/runs/live", lambda r: held.append(r))
        posts = []
        pg.on("response", lambda r: posts.append(r.status) if r.request.method == "POST" and r.url.endswith("/api/runs") else None)
        with pg.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/runs")):
            pg.get_by_test_id("run-start").click()
        enabled = pg.get_by_test_id("run-start").is_enabled()
        label = pg.get_by_test_id("run-start").inner_text()
        if enabled:
            with pg.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/api/runs")):
                pg.get_by_test_id("run-start").click()
        time.sleep(0.5)
        for r in held:
            try: r.continue_()
            except Exception: pass
        pg.unroute("**/api/runs/live")
        say("Runs bug 1 (NoStartWhileLive)", enabled and len(posts) == 2,
            f"right after the first start returned, Run all was {'enabled' if enabled else 'disabled'} ({label!r}); start responses: {posts}")
        ctx.close()

    if want("runs-2"):
        wait_idle()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page()
        start_run(pg)
        pg.get_by_test_id("run-start").click()
        expect(pg.get_by_test_id("live-run-pill")).to_be_visible(timeout=8000)
        pg.route("**/api/**", lambda r: r.abort())
        expect(pg.get_by_text("The API is down")).to_be_visible(timeout=10000)
        pill = pg.get_by_test_id("live-run-pill")
        pulses = pill.count() > 0 and "live-pulse" in (pill.get_attribute("class") or "")
        text = pill.inner_text() if pill.count() else "(no pill)"
        pg.screenshot(path=os.environ.get("REPLAY_SHOT", "replay-runs-2.png"))
        say("Runs bug 2 (NoPulseWhenDown)", pulses, f"screen says the API is down; pill: {text!r}, pulsing={pulses}")
        pg.unroute("**/api/**"); ctx.close()

    if want("runs-3"):
        wait_idle()
        ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page()
        start_run(pg)
        pg.get_by_test_id("run-start").click()
        expect(pg.get_by_test_id("live-run-pill")).to_be_visible(timeout=8000)
        held = []
        pg.route(re.compile(r".*/api/runs\?.*"), lambda r: held.append(r))
        for _ in range(90):
            if jget("/api/runs?limit=1")[0]["state"] in ("failed", "done"): break
            time.sleep(1)
        pill = pg.get_by_test_id("live-run-pill")
        try:
            expect(pill).to_have_count(0, timeout=20000)
            gone_while_held = True
        except AssertionError:
            gone_while_held = False
        for r in held:
            try: r.continue_()
            except Exception: pass
        pg.unroute(re.compile(r".*/api/runs\?.*"))
        expect(pill).to_have_count(0, timeout=30000)
        state = pg.get_by_test_id("run-state").first.inner_text()
        api_state = jget("/api/runs?limit=1")[0]["state"]
        say("Runs bug 3 (PanelNotStale)", api_state in ("failed", "done") and not re.search(r"Failed|Done", state, re.I),
            f"pill gone ({'while the list was held' if gone_while_held else 'after the list answered'}), server says {api_state}, panel says {state!r}")
        ctx.close()

    b.close()

print()
for bug, rep, d in out:
    print(("REPRODUCED  " if rep else "not repro'd ") + bug)
