"""JEV history: batch and single mode in both themes, replay mid-step, reduced motion, and the
links from Runs health checks and the register drawer. Read back from the page and checked
against /api/jev/*. Screenshots 27-34. Data: the demo database's live runs (jev_calls)."""
import json
import re
import urllib.parse
import urllib.request

from playwright.sync_api import expect, sync_playwright

UI, API, SHOTS = "http://localhost:5180", "http://127.0.0.1:8010", "/workspace/ui_build/shots"
STEP_MS = 2400
NEAR = 0.07
results = []


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def api(path, **q):
    url = f"{API}{path}" + ("?" + urllib.parse.urlencode(q, doseq=True) if q else "")
    return json.load(urllib.request.urlopen(url))


def outcome(r, t):
    if r["error_category"] or r["decision"] in (None, "unknown"):
        return "unknown"
    if r["deciding_p"] is not None and r["deciding_question"] not in (None, "family") and abs(r["deciding_p"] - t) <= NEAR:
        return "borderline"
    return r["decision"]


def theme(ctx, name):
    ctx.add_init_script(f"""localStorage.setItem('job-ops.settings.v1', JSON.stringify(
      Object.assign(JSON.parse(localStorage.getItem('job-ops.settings.v1') || '{{}}'), {{theme: '{name}'}})))""")


with sync_playwright() as p:
    b = p.chromium.launch()
    errors = []
    runs = api("/api/jev/runs")
    newest = runs[0]["run_id"]
    t = api("/api/meta")["jev"]["threshold"]
    ad = [r for r in api("/api/jev/calls", run_id=newest, kind="ad")["rows"] if r["question_set"] == "ad"]
    canary = [r for r in api("/api/jev/calls", run_id=newest, kind="canary")["rows"] if r["question_set"] == "ad"]
    ok("newest run has stored scorer calls", ad and all(r["origin"] == "scorer" for r in ad), f"{newest}: {len(ad)} ad, {len(canary)} canary")

    for name in ("dark", "light"):
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        theme(ctx, name)
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{UI}/history")
        expect(pg.get_by_test_id("history-row").first).to_be_visible()
        ok(f"{name}: theme applied", pg.evaluate("document.documentElement.dataset.theme") == name)
        if name == "dark":
            ok("batch opens the newest run", pg.get_by_test_id("history-run").input_value() == newest)
            ok("one row per ad call", pg.get_by_test_id("history-row").count() == len(ad))
            want = {o: sum(outcome(r, t) == o for r in ad) for o in ("accept", "borderline", "reject", "unknown")}
            got = {o: int(pg.get_by_test_id(f"history-outcome-count-{o}").inner_text()) for o in want}
            ok("decision counts match the API rows", got == want, str(got))
            tiers = api("/api/jev/calls", run_id=newest, kind="ad")["summary"]["tiers"]
            gt = {k: int(pg.get_by_test_id(f"history-tier-count-{k}").inner_text()) for k in tiers}
            ok("tier counts match the API summary", gt == tiers, str(gt))
            pg.get_by_test_id("history-kind-canary").click()
            expect(pg).to_have_url(re.compile(r"kind=canary"))
            expect(pg.get_by_test_id("history-row")).to_have_count(len(canary))
            ok("canary toggle shows the golden jobs", pg.get_by_test_id("history-row").count() == len(canary))
            pg.get_by_test_id("history-sort-p").click()
            ps = [float(x) for x in pg.locator("[data-testid=history-row] td:nth-child(6)").all_inner_texts()]
            ok("sort by deciding p is descending", ps == sorted(ps, reverse=True), str(ps))
            pg.get_by_test_id("history-outcome-borderline").click()
            bl = [r for r in canary if outcome(r, t) == "borderline"]
            expect(pg.get_by_test_id("history-row")).to_have_count(len(bl))
            ok("Borderline filter keeps calls within 0.07 of 0.55", len(bl) >= 1, f"{len(bl)} borderline")
            pg.get_by_test_id("history-outcome-borderline").click()
        else:
            pg.get_by_test_id("history-kind-canary").click()
            expect(pg.get_by_test_id("history-row")).to_have_count(len(canary))
        pg.screenshot(path=f"{SHOTS}/{27 if name == "dark" else 28}-history-batch-{name}.png")

        top = max(canary, key=lambda r: (r["decision"] == "accept", r["deciding_p"] or 0))
        pg.locator(f"[data-testid=history-row][data-call='{top['id']}']").click()
        expect(pg).to_have_url(re.compile(rf"/history/{top['id']}"))
        expect(pg.get_by_test_id("jev-diagram")).to_be_visible()
        if name == "dark":
            win = pg.locator("[data-testid^=outcome-][data-winner]")
            ok("one winner, and it is the API outcome", win.count() == 1 and win.get_attribute("data-testid") == f"outcome-{outcome(top, t)}")
            ok("deciding p matches", pg.get_by_test_id("deciding-p").inner_text() == f"{top['deciding_p']:.2f}")
            ok("winner wire flows", "wire-flow" in (pg.get_by_test_id("winner-wire").get_attribute("class") or ""))
            ok("node shows the model", top["model"] in pg.get_by_test_id("jev-node").inner_text())
            ok("four input cards", all(pg.get_by_test_id(f"input-{c}").count() == 1 for c in ("role", "source", "description", "fs")))
            jc = api("/api/jev/job-calls", ref_id=top["ref_id"])
            pts = [c for c in jc if c["question_set"] == "ad" and not c["error_category"]]
            expect(pg.get_by_test_id("timeline-point")).to_have_count(len(pts))
            ok("timeline has one point per run", len(pts) >= 2, f"{len(pts)} runs")
        pg.wait_for_timeout(500)
        pg.screenshot(path=f"{SHOTS}/{29 if name == "dark" else 30}-history-call-{name}.png", full_page=True, animations="disabled")
        if name == "dark":
            pg.get_by_test_id("question-panel").locator("summary").click()
            expect(pg.get_by_test_id("question-row")).to_have_count(16)
            ok("16 question bars with the threshold mark", pg.get_by_test_id("threshold-mark").count() == 15)
            pg.get_by_test_id("question-panel").screenshot(path=f"{SHOTS}/31-history-questions.png")

            pg.get_by_test_id("replay-play").click()
            bar = pg.get_by_test_id("replay-bar")
            expect(bar).to_have_attribute("data-replay", "playing")
            first = pg.get_by_test_id("jev-diagram").get_attribute("data-call")
            pg.wait_for_timeout(STEP_MS + 1300)
            expect(bar).to_have_attribute("data-index", "1")
            second = pg.get_by_test_id("jev-diagram").get_attribute("data-call")
            ok("replay moves to the next call", first != second, f"{first} -> {second}")
            pg.wait_for_timeout(150)
            pg.screenshot(path=f"{SHOTS}/32-history-replay-mid.png")
            pg.get_by_test_id("replay-pause").click()
            pg.wait_for_timeout(STEP_MS + 500)
            ok("paused replay holds its call", bar.get_attribute("data-replay") == "paused" and bar.get_attribute("data-index") == "1")
            pg.get_by_test_id("replay-play").click()
            expect(bar).to_have_attribute("data-replay", "playing")
            pg.get_by_test_id("replay-stop").click()
            expect(bar).to_have_attribute("data-replay", "idle")
            ok("Stop returns to the route's call", pg.get_by_test_id("jev-diagram").get_attribute("data-call") == str(top["id"]))
        ctx.close()

    ctx = b.new_context(viewport={"width": 1600, "height": 1000}, reduced_motion="reduce")
    pg = ctx.new_page()
    pg.goto(f"{UI}/history/{canary[0]['id']}")
    expect(pg.get_by_test_id("jev-diagram")).to_be_visible()
    ok("reduced motion: the winner wire does not flow", "wire-flow" not in (pg.get_by_test_id("winner-wire").get_attribute("class") or ""))
    pg.get_by_test_id("replay-next").click()
    expect(pg.get_by_test_id("replay-bar")).to_have_attribute("data-replay", "paused")
    ok("reduced motion: Next still steps", pg.get_by_test_id("replay-bar").get_attribute("data-index") == "0")
    pg.screenshot(path=f"{SHOTS}/33-history-reduced-motion.png")

    pg.goto(f"{UI}/runs")
    pg.get_by_test_id("run-health-all").first.click()
    link = pg.locator("[data-testid=health-item][data-check=canary] [data-testid=check-history-link]").first
    expect(link).to_be_visible()
    pg.locator("[data-testid=health-item][data-check=canary]").first.screenshot(path=f"{SHOTS}/34-runs-check-history-link.png")
    link.click()
    expect(pg).to_have_url(re.compile(r"/history\?.*kind=canary"))
    expect(pg.get_by_test_id("history-row").first).to_be_visible()
    ok("health check link opens the canary view", pg.get_by_test_id("history-kind-canary").get_attribute("aria-checked") == "true")

    job = ad[0]
    pg.goto(f"{UI}/history/job/{job['ref_id']}")
    expect(pg).to_have_url(re.compile(r"/history/\d+"))
    ok("by-job route opens the job's newest call", pg.get_by_test_id("jev-diagram").get_attribute("data-call") == str(job["id"]))
    ctx.close()
    ok("no page errors", not errors, "; ".join(errors[:3]))
    b.close()

print(f"{sum(results)}/{len(results)} PASS")
