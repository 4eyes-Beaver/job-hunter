import { describe, expect, it } from "vitest";
import type { Evidence, Moved } from "@/api/types";
import { jobId, parseJobId } from "@/api/keys";
import { chipsOf, compactSearch, parseRegisterSearch, toQuery } from "@/domain/filters";
import { verdictText } from "@/domain/jev";
import { appliedDateShort, lockOutcome, showsAppliedDate, STATUSES, statusLook, unlockLatch, unlockScope, type MetaRules } from "@/domain/status";
import { adHref, DECISION_KEYS, decisionFor, HOTKEYS, isOpenAdKey, keyId, keyLabel, LIFECYCLE_KEYS, lockedHint, pushUndo, step, undoBatches, undoNotice } from "@/domain/triage";
import { DEFAULTS, DRAWER_MAX, parseSettings } from "@/lib/settings";

const rules: MetaRules = {
  protected: ["Applied", "Interview", "Passed", "Rejected"],
  semi_protected: ["Pending Review"],
  allowed_forward: { Passed: ["Applied"], Applied: ["Interview", "Rejected"], Interview: ["Applied", "Rejected"] },
  user_forward: { "Pending Review": ["Applied", "Apply", "Passed", "Skip", "Watch"] },
};

describe("lockOutcome mirrors the server lock rules", () => {
  it("keeps a protected row unless the move is forward", () => {
    expect(lockOutcome(rules, "Passed", "Apply", "none")).toBe("kept");
    expect(lockOutcome(rules, "Applied", "Interview", "none")).toBe("moves");
    expect(lockOutcome(rules, "Applied", "Watch", "none")).toBe("kept");
  });
  it("moves anything with unlock=all", () => {
    expect(lockOutcome(rules, "Passed", "Apply", "all")).toBe("moves");
  });
  it("moves Pending review in one step for your triage, and keeps it for other moves", () => {
    for (const to of ["Apply", "Watch", "Passed", "Skip", "Applied"] as const) {
      expect(lockOutcome(rules, "Pending Review", to, "none")).toBe("moves");
    }
    expect(lockOutcome(rules, "Pending Review", "New", "none")).toBe("kept");
    expect(lockOutcome(rules, "Pending Review", "Interview", "none")).toBe("kept");
    expect(lockOutcome(rules, "Pending Review", "New", "all")).toBe("moves");
  });
  it("reports no-ops", () => {
    expect(lockOutcome(rules, "New", "New", "none")).toBe("unchanged");
  });
  it("maps the Unlock toggle to a scope", () => {
    expect(unlockScope(true)).toBe("all");
    expect(unlockScope(false)).toBe("none");
  });
});

describe("Application moves follow the server lock rules", () => {
  it("Apply, Watch and Passed move to Applied without Unlock", () => {
    for (const from of ["Apply", "Watch", "Passed", "New", "Skip"] as const) expect(lockOutcome(rules, from, "Applied", "none")).toBe("moves");
  });
  it("Pending review moves to Applied in one step (your triage)", () => {
    expect(lockOutcome(rules, "Pending Review", "Applied", "none")).toBe("moves");
  });
  it("Applied moves forward to Interview and Rejected; Passed moves nowhere else", () => {
    expect(lockOutcome(rules, "Applied", "Interview", "none")).toBe("moves");
    expect(lockOutcome(rules, "Applied", "Rejected", "none")).toBe("moves");
    expect(lockOutcome(rules, "Passed", "Interview", "none")).toBe("kept");
    expect(lockOutcome(rules, "Rejected", "Interview", "none")).toBe("kept");
  });
  it("shows the applied date only on application statuses, short in the grid", () => {
    expect(STATUSES.filter(showsAppliedDate)).toEqual(["Applied", "Interview", "Rejected", "No Reply after applied", "Likely Auto-Filtered"]);
    const now = new Date("2026-10-25T05:00:00Z");
    expect(appliedDateShort("2026-10-25T03:05:30+00:00", now)).toBe("25 Oct");
    expect(appliedDateShort("2025-03-02T03:05:30+00:00", now)).toBe("2 Mar 2025");
  });
  it("says to press Unlock when a change was kept locked", () => {
    const kept = { kept_locked: [{ base_url: "b", ref_id: "1", status: "Pending Review" as const }] };
    expect(lockedHint(kept, "none")).toBe(" Locked: press Unlock, then try again.");
    expect(lockedHint(kept, "all")).toBe("");
    expect(lockedHint({ kept_locked: [] }, "none")).toBe("");
  });
});

describe("Unlock applies to one change", () => {
  it("spends Unlock on the next change and locks again", () => {
    const seen: boolean[] = [];
    const latch = unlockLatch((on) => seen.push(on));
    latch.set(true);
    expect(latch.take()).toBe("all");
    expect(latch.on).toBe(false);
    expect(latch.take()).toBe("none");
    expect(seen).toEqual([true, false]);
  });
  it("gives two quick changes one Unlock, not two", () => {
    const latch = unlockLatch(() => {});
    latch.set(true);
    expect([latch.take(), latch.take()]).toEqual(["all", "none"]);
  });
  it("sends no Unlock when it was never turned on", () => {
    expect(unlockLatch(() => {}).take()).toBe("none");
  });
});

describe("status looks", () => {
  it("gives every status a distinct glyph (colour is never the only cue)", () => {
    const glyphs = STATUSES.map((s) => statusLook(s).glyph);
    expect(new Set(glyphs).size).toBe(STATUSES.length);
  });
});

describe("triage", () => {
  const m = (ref: string, from: Moved["from_status"]): Moved => ({ base_url: "b", ref_id: ref, from_status: from, to_status: "Apply" });
  it("undo groups moved rows by their previous status", () => {
    const batches = undoBatches({ label: "x", moved: [m("1", "New"), m("2", "Pending Review"), m("3", "New")] });
    expect(batches.map((b) => [b.status, b.items.map((i) => i.ref_id)])).toEqual([["New", ["1", "3"]], ["Pending Review", ["2"]]]);
  });
  it("undo never sends Unlock all; each row carries the status your move gave it (compare-and-set)", () => {
    const [b] = undoBatches({ label: "1 row → Apply", moved: [m("1", "New")] });
    expect(b).toEqual({ status: "New", unlock: "none", items: [{ base_url: "b", ref_id: "1", expected_status: "Apply" }] });
  });
  it("undo names rows that changed since your move instead of overwriting them", () => {
    const res = { updated: [], unchanged: [], kept_locked: [], missing: [],
                  conflicts: [{ base_url: "b", ref_id: "1", status: "Skip" as const, expected_status: "Apply" as const }] };
    const n = undoNotice("1 row → Apply", [res]);
    expect(n.tone).toBe("warn");
    expect(n.text).toContain("1 row was not restored: changed since your move (now Skip)");
  });
  it("undo reports a plain restore when nothing changed since", () => {
    const res = { updated: [{ base_url: "b", ref_id: "1", from_status: "Apply" as const, to_status: "New" as const }],
                  unchanged: [], kept_locked: [], missing: [], conflicts: [] };
    expect(undoNotice("1 row → Apply", [res])).toEqual({ tone: "info", text: "Undid: 1 row → Apply. Restored 1." });
  });
  it("does not push an undo entry when nothing moved (all rows kept locked)", () => {
    expect(pushUndo([], { label: "x", moved: [] })).toEqual([]);
  });
  it("caps the undo stack", () => {
    let s: ReturnType<typeof pushUndo> = [];
    for (let i = 0; i < 25; i++) s = pushUndo(s, { label: String(i), moved: [m(String(i), "New")] }, 20);
    expect(s).toHaveLength(20);
    expect(s[0]?.label).toBe("5");
  });
  it("maps the Application keys: Shift+A Applied, I Interview, Shift+R Rejected", () => {
    expect(decisionFor("A", true)).toBe("Applied");
    expect(decisionFor("i")).toBe("Interview");
    expect(decisionFor("R", true)).toBe("Rejected");
    expect(decisionFor("a", true)).toBe("Applied");
  });
  it("keeps the triage letters without Shift, also with Caps Lock on", () => {
    expect(decisionFor("a")).toBe("Apply");
    expect(decisionFor("A")).toBe("Apply");
    expect(decisionFor("r")).toBe("Pending Review");
    expect(decisionFor("I", true)).toBeNull();
    expect(decisionFor("p", true)).toBeNull();
  });
  it("gives every status key its own key and Shift pair, clear of the navigation keys", () => {
    const all = [...DECISION_KEYS, ...LIFECYCLE_KEYS];
    expect(new Set(all.map(keyId)).size).toBe(all.length);
    const nav = ["j", "k", "o", "x", "u", "f", "z", "/", "?"];
    expect(all.filter((k) => !k.shift && nav.includes(k.key))).toEqual([]);
    expect(LIFECYCLE_KEYS.map(keyLabel)).toEqual(["Shift+A", "I", "Shift+R"]);
    expect(LIFECYCLE_KEYS.map((k) => k.status)).toEqual(["Applied", "Interview", "Rejected"]);
  });
  it("lists the Application keys in the hotkey list", () => {
    expect(HOTKEYS).toContainEqual({ keys: "Shift+A I Shift+R", does: "Application: set Applied, Interview, Rejected" });
    expect(HOTKEYS).toContainEqual({ keys: "A W R P S N", does: "Triage: set Apply, Watch, Pending review, Passed, Skip, New" });
  });
  it("undoes Applied back to the status it came from, guarded by Applied", () => {
    const b = undoBatches({ label: "1 row → Applied", moved: [{ base_url: "b", ref_id: "1", from_status: "Apply", to_status: "Applied" }] });
    expect(b).toEqual([{ status: "Apply", items: [{ base_url: "b", ref_id: "1", expected_status: "Applied" }], unlock: "none" }]);
  });
  it("maps letter keys to statuses and J/K clamps to the page", () => {
    expect(decisionFor("a")).toBe("Apply");
    expect(decisionFor("q")).toBeNull();
    expect(step(-1, 1, 5)).toBe(0);
    expect(step(4, 1, 5)).toBe(4);
    expect(step(0, -1, 5)).toBe(0);
    expect(step(0, 1, 0)).toBe(-1);
  });
});

describe("register URL state", () => {
  it("parses junk to safe defaults", () => {
    const s = parseRegisterSearch({ view: "nope", sort: "drop table", size: "7", page: "-3", minAnzsco: "x" });
    expect(s).toMatchObject({ view: "queue", sort: "anzsco_score", size: 50, page: 0, minAnzsco: null });
    expect(compactSearch(s)).toEqual({});
  });
  it("keeps a numeric search from a hand-typed URL", () => {
    expect(parseRegisterSearch({ q: 1001 }).q).toBe("1001");
    expect(parseRegisterSearch({ board: 7 }).board).toEqual(["7"]);
  });

  it("round-trips a job id and pages server-side", () => {
    const id = jobId({ base_url: "https://x/1", ref_id: "1" });
    const s = parseRegisterSearch({ view: "all", page: "2", size: "100", job: id });
    expect(parseJobId(s.job)).toBe(id);
    expect(toQuery(s)).toMatchObject({ status: [], limit: 100, offset: 200 });
  });
  it("writes lists as comma strings and reads them back", () => {
    const s = parseRegisterSearch({ board: "seek,indeed", lane: ["a"] });
    expect(s.board).toEqual(["seek", "indeed"]);
    expect(compactSearch(s)).toEqual({ board: "seek,indeed", lane: "a" });
  });
  it("turns each filter into a removable chip", () => {
    const s = parseRegisterSearch({ board: ["seek", "indeed"], q: "analyst", minAnzsco: "60" });
    const chips = chipsOf(s);
    expect(chips.map((c) => c.label)).toEqual(["Board: seek", "Board: indeed", "Search: “analyst”", "ANZSCO ≥ 60/100"]);
    expect(chips[0]?.without.board).toEqual(["indeed"]);
  });
});

describe("JEV verdict text", () => {
  const c = (id: string, p: number) => ({ id, p, question: id, met: p >= 0.55 });
  const ev: Evidence = {
    threshold: 0.55,
    min_core: 2,
    core: [c("anzsco_t1", 0.9), c("anzsco_t2", 0.6), c("anzsco_t3", 0.1)],
    context: [c("anzsco_t6", 0.2)],
    disqualifiers: [c("ex_sales", 0.8)],
    family: "other",
    family_allowed: false,
    fit_level: null,
  };
  it("says what was met and why it rejected, in words", () => {
    const v = verdictText("reject", ev);
    expect(v.headline).toBe("Reject: 2 of 3 core duties met (needs 2)");
    expect(v.detail).toMatch(/^0 of 1 context duties met; disqualified by .+; role family “other” is outside scope\.$/);
  });
  it("handles a row with no score", () => {
    expect(verdictText(null, null).detail).toBe("This row has no JEV score yet.");
  });
});

describe("settings parse at the localStorage boundary", () => {
  it("rejects junk and clamps the drawer", () => {
    expect(parseSettings("nope")).toEqual(DEFAULTS);
    const s = parseSettings({ theme: "neon", drawerWidth: 9999, columns: ["bogus"], savedViews: [{ name: 1 }] });
    expect(s.theme).toBe(DEFAULTS.theme);
    expect(s.drawerWidth).toBe(DRAWER_MAX);
    expect(s.columns).toEqual(DEFAULTS.columns);
    expect(parseSettings({ columns: ["status", "fit"] }).columns).toEqual(["status", "fit", "tier", "why"]);
    expect(parseSettings({ columns: ["status", "fit"], tierColumn: true, whyColumn: true }).columns).toEqual(["status", "fit"]);
    expect(parseSettings({ columns: ["status", "fit"], tierColumn: true }).columns).toEqual(["status", "fit", "why"]);
    expect(s.savedViews).toEqual([]);
  });
});

describe("open job ad (finding 5)", () => {
  it("Shift+O opens the ad; plain o still opens the drawer", () => {
    expect(isOpenAdKey("O", true)).toBe(true);
    expect(isOpenAdKey("o", false)).toBe(false);
    expect(HOTKEYS.some((h) => h.keys === "Shift+O")).toBe(true);
  });
  it("opens only http and https links", () => {
    expect(adHref("https://www.seek.com.au/job/1")).toBe("https://www.seek.com.au/job/1");
    expect(adHref("javascript:alert(1)")).toBeNull();
    expect(adHref("not a url")).toBeNull();
    expect(adHref(null)).toBeNull();
  });
});
