import { describe, expect, it } from "vitest";
import { STATUSES } from "@/domain/status";
import { DECIDE_KEYS, statusSegments, unblockItems } from "@/domain/dashboard";

describe("unblockItems", () => {
  const none = { lastRun: null, failedChecks: [], scorerProblems: null, dbProblems: 0, unscored: 0 };
  it("is empty when nothing is blocked", () => {
    expect(unblockItems(none)).toEqual([]);
  });
  it("lists broken things (red) before waiting work (amber), each with a link", () => {
    const items = unblockItems({
      lastRun: { run_id: "r9", state: "failed", error: "rc 2", failed_step: "score" },
      failedChecks: [{ check: "canary", detail: "2 golden jobs moved" }],
      scorerProblems: ["OPENAI key missing."], dbProblems: 1, unscored: 4,
    });
    expect(items.map((i) => [i.id, i.tone])).toEqual([
      ["unblock-run", "fail"], ["unblock-check-canary", "fail"], ["unblock-scorer", "fail"], ["unblock-db", "fail"], ["unblock-new", "warn"]]);
    expect(items[0]?.link).toEqual({ to: "/runs", search: { run: "r9" } });
    expect(items[0]?.text).toBe("Step score. rc 2");
    expect(items[1]?.link).toEqual({ to: "/history", search: { kind: "canary" } });
    expect(items[4]?.link).toEqual({ to: "/runs", search: { new: "score" } });
    expect(items[4]?.title).toBe("4 New jobs not scored yet");
  });
});

describe("statusSegments", () => {
  it("drops empty statuses and keeps register order", () => {
    const segs = statusSegments({ Skip: 30, New: 5, Applied: 0, "Pending Review": 2 });
    const order = segs.map((s) => STATUSES.indexOf(s.status));
    expect(order).toEqual([...order].sort((a, b) => a - b));
    expect(segs.map((s) => s.status).sort()).toEqual(["New", "Pending Review", "Skip"]);
    expect(segs.reduce((a, s) => a + s.count, 0)).toBe(37);
    expect(segs.some((s) => s.status === "Applied")).toBe(false);
  });
  it("keeps Pass for your manual pass and Skip for JEV or you", () => {
    expect(DECIDE_KEYS).toEqual({ a: "Apply", w: "Watch", p: "Passed", s: "Skip" });
  });
});
