"""Match tier: chips, the tier filter, sort by tier and the dashboard counts, read back from the page
and checked against the API. Screenshots 23-25."""
import json
import re
import urllib.parse
import urllib.request

from playwright.sync_api import expect, sync_playwright

UI, API, SHOTS = "http://localhost:5180", "http://127.0.0.1:8010", "/workspace/ui_build/shots"
HIGH, MID = 60, 40
results = []


def ok(name, cond, detail=""):
    results.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f" — {detail}" if detail else ""), flush=True)


def api(path, **q):
    url = f"{API}{path}" + ("?" + urllib.parse.urlencode(q, doseq=True) if q else "")
    return json.load(urllib.request.urlopen(url))


def rule(a, f):
    a_hi, f_hi = a is not None and a > HIGH, f is not None and f > HIGH
    if a_hi and f_hi:
        return "top"
    if a_hi or f_hi:
        return "highlight"
    if a is not None and f is not None and a > MID and f > MID:
        return "review"
    return "below"


def grid_tiers(pg):
    chips = pg.get_by_test_id("register-grid").get_by_test_id("tier-chip")
    return [chips.nth(i).get_attribute("data-tier") for i in range(chips.count())]


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1600, "height": 1100})
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    ok("API limits are 60 and 40", api("/api/meta")["tiers"] == {"high": 60.0, "mid": 40.0})
    facets = api("/api/facets")["by_tier"]

    pg.goto(f"{UI}/")
    expect(pg.get_by_test_id("dash-tier-top")).to_contain_text(str(facets["top"]))
    shown = {t: re.search(r"\n(\d+)\n", pg.get_by_test_id(f"dash-tier-{t}").inner_text()).group(1) for t in facets}
    ok("dashboard counts equal /api/facets by_tier", {t: int(n) for t, n in shown.items()} == facets, str(shown))
    pg.get_by_test_id("tier-counts").screenshot(path=f"{SHOTS}/25-dashboard-tier-counts.png")
    pg.get_by_test_id("dash-tier-highlight").click()
    expect(pg).to_have_url(re.compile(r"/register\?.*tier=highlight"))
    expect(pg.get_by_test_id("register-row").first).to_be_visible()
    ok("dashboard link opens the Highlight filter", pg.get_by_test_id("tier-highlight").get_attribute("aria-checked") == "true")

    pg.goto(f"{UI}/register?view=all")
    expect(pg.get_by_test_id("register-row").first).to_be_visible()
    pg.get_by_test_id("sort-by-tier").click()
    expect(pg).to_have_url(re.compile(r"sort=tier"))
    expect(pg.get_by_test_id("sort-by-tier")).to_have_text("Sorted by tier")
    page = api("/api/jobs/v2", sort="tier", order="desc", limit=50)
    want = [rule(r["anzsco_score"], r["fit_score"]) for r in page["rows"]]
    expect(pg.get_by_test_id("register-grid").get_by_test_id("tier-chip").first).to_have_attribute("data-tier", want[0])
    got = grid_tiers(pg)
    ok("grid chips (matchTier) equal the brief's rule for 50 rows", got == want, f"{got[:6]}…")
    ok("API row tier equals the brief's rule", [r["tier"] for r in page["rows"]] == want)
    order = {"top": 0, "highlight": 1, "review": 2, "below": 3}
    ok("sort by tier puts Top match first", [order[t] for t in got] == sorted(order[t] for t in got), got[0])
    counts = {t: int(pg.get_by_test_id(f"tier-count-{t}").inner_text()) for t in order}
    ok("filter counts equal API tier_counts", counts == page["tier_counts"], str(counts))
    ok("filter counts add up to the total", sum(counts.values()) == page["total"], str(page["total"]))
    pg.screenshot(path=f"{SHOTS}/23-register-tier-chips.png")

    pg.get_by_test_id("tier-review").click()
    expect(pg).to_have_url(re.compile(r"tier=review"))
    expect(pg.get_by_test_id("register-grid").get_by_test_id("tier-chip").first).to_have_attribute("data-tier", "review")
    rv = grid_tiers(pg)
    ok("Review filter shows only Review rows", rv and set(rv) == {"review"}, f"{len(rv)} rows")
    ok("Review rows = Review count", len(rv) == min(50, counts["review"]), f"{len(rv)} vs {counts['review']}")
    full = api("/api/jobs/v2", tier="review", limit=500)["rows"]
    ok("every API Review row is both >40 and not >60 on either",
       all(MID < r["anzsco_score"] <= HIGH and MID < r["fit_score"] <= HIGH for r in full), f"{len(full)} rows")
    ok("filter chip names the tier", "Tier: Review" in pg.locator("main").inner_text())
    ok("counts keep all tiers while filtered", int(pg.get_by_test_id("tier-count-below").inner_text()) == counts["below"])
    pg.screenshot(path=f"{SHOTS}/24-register-tier-filter.png")

    ok("no row badge says plain 'Review'", all(t.startswith("▲ Check scoring") for t in pg.get_by_test_id("job-flag-badge").all_inner_texts()))
    pg.get_by_test_id("tier-review").click()
    expect(pg.get_by_test_id("tier-all")).to_have_attribute("aria-checked", "true")
    ok("click again clears the tier", "tier=" not in pg.url)

    def add_flag(route):
        body = route.fetch().json()
        body["rows"][0]["flags"] = [{"flag": "near_threshold", "run_id": "injected-in-test", "detail": "test flag"}]
        route.fulfill(json=body)
    pg.route(re.compile(r".*/api/jobs/v2.*"), add_flag)
    pg.goto(f"{UI}/register?view=all&sort=tier")
    badge = pg.get_by_test_id("job-flag-badge").first
    expect(badge).to_be_visible()
    ok("health badge reads 'Check scoring'", badge.inner_text().strip() == "▲ Check scoring", badge.inner_text())
    row = pg.get_by_test_id("register-row").first
    ok("the same row keeps its tier chip", row.get_by_test_id("tier-chip").get_attribute("data-tier") == "top")
    row.screenshot(path=f"{SHOTS}/26-check-scoring-badge-and-tier.png")
    pg.unroute(re.compile(r".*/api/jobs/v2.*"))

    ok("no page errors", not errors, "; ".join(errors))
    b.close()
print(f"{sum(results)}/{len(results)} passed")
