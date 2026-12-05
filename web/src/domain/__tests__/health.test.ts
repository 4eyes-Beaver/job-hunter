import { describe, expect, it } from "vitest";
import type { RunCheck } from "@/api/types";
import { CHECK_TEXT, CHECKS, checkText, flagLabel, healthLook, healthSummary, needsAttention, runHealthLook, runHealthSummary } from "@/domain/health";

const check = (name: string, severity: RunCheck["severity"]): RunCheck => ({
  check: name, severity, value: null, observed: null, threshold: null, detail: `${name} detail`, created_at: "2026-10-25T00:00:00+00:00",
});

describe("run health in plain words", () => {
  it("has a title and a next step for every check the backend writes", () => {
    for (const c of CHECKS) {
      expect(CHECK_TEXT[c].title.length).toBeGreaterThan(5);
      expect(CHECK_TEXT[c].todo.length).toBeGreaterThan(10);
    }
  });
  it("shows an unknown check by its name instead of hiding it", () => {
    expect(checkText("new_check").title).toBe("new check");
  });
  it("gives each severity a word and a glyph, not only a colour", () => {
    expect(healthLook("fail")).toMatchObject({ text: "Checks failed", glyph: "✕", tone: "fail" });
    expect(healthLook("warn")).toMatchObject({ text: "Warnings", tone: "warn" });
    expect(healthLook("ok").tone).toBe("ok");
    expect(healthLook(null).text).toBe("Not checked");
  });
  it("puts the run's own failure first, so a failed run never reads as passed", () => {
    const allOk = [check("input_boards", "ok"), check("trace_scored", "ok")];
    expect(runHealthLook({ state: "failed", health: "ok", checks: allOk })).toMatchObject({ text: "Run failed", glyph: "✕", tone: "fail" });
    expect(runHealthLook({ state: "failed", health: null })).toMatchObject({ text: "Run failed" });
    expect(runHealthLook({ health: "fail", checks: [check("run_outcome", "fail"), ...allOk] }).text).toBe("Run failed");
    for (const state of ["failed", "done", "scoring", null, undefined]) {
      for (const health of ["ok", "warn", "fail", null, undefined] as const) {
        for (const checks of [undefined, [], allOk]) {
          const look = runHealthLook({ state, health, checks });
          if (state === "failed") expect(look.text).toBe("Run failed");
          if (!health || checks?.length === 0) expect(look.text).not.toBe("Checks passed");
        }
      }
    }
  });
  it("reads a finished run without checks as not checked, even if a health value came with it", () => {
    expect(runHealthLook({ state: "done", health: "ok", checks: [] }).text).toBe("Not checked");
    expect(runHealthLook({ state: "done", health: null }).text).toBe("Not checked");
    expect(runHealthLook({ state: "done", health: "ok", checks: [check("trace_scored", "ok")] }).text).toBe("Checks passed");
    expect(runHealthLook({ state: "done", health: "warn" }).text).toBe("Warnings");
  });
  it("says a failed run failed before it counts the checks", () => {
    const allOk = [check("input_boards", "ok"), check("trace_scored", "ok")];
    expect(runHealthSummary("failed", allOk)).toBe("The run failed. Its 2 stored checks only cover the steps before the failure.");
    expect(runHealthSummary("failed", [])).toBe("The run failed before any check ran.");
    expect(runHealthSummary("failed", [check("run_outcome", "fail"), ...allOk])).toBe("1 failed.");
    expect(runHealthSummary("done", allOk)).toBe("All 2 checks passed.");
  });
  it("summarises the counts", () => {
    expect(healthSummary([check("canary", "fail"), check("input_boards", "warn"), check("jev_model", "warn"), check("trace_scored", "ok")]))
      .toBe("1 failed, 2 warnings.");
    expect(healthSummary([check("trace_scored", "ok")])).toBe("All 1 checks passed.");
    expect(healthSummary([])).toBe("No checks for this run.");
  });
  it("lists only the problems by default", () => {
    expect(needsAttention([check("canary", "fail"), check("trace_scored", "ok")]).map((c) => c.check)).toEqual(["canary"]);
  });
  it("names every review flag", () => {
    expect(flagLabel("near_threshold")).toBe("Near threshold, review");
    expect(flagLabel("contradiction")).toBe("Decision contradicts rules");
  });
});

describe("checks polling window", () => {
  it("waits for checks only shortly after a run ends", async () => {
    const { checksPending, CHECKS_GRACE_MS } = await import("@/api/queries");
    const end = "2026-10-25T00:00:00+00:00";
    expect(checksPending(end, Date.parse(end) + 10_000)).toBe(true);
    expect(checksPending(end, Date.parse(end) + CHECKS_GRACE_MS + 1)).toBe(false);
    expect(checksPending(null, Date.now())).toBe(false);
  });
});
