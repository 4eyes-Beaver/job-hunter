import { describe, expect, it } from "vitest";
import { STATUS_MEANING, STATUSES, writerLabel } from "@/domain/status";

describe("one meaning per status", () => {
  it("has a meaning for every status, and no two statuses share one", () => {
    expect(Object.keys(STATUS_MEANING).sort()).toEqual([...STATUSES].sort());
    expect(new Set(Object.values(STATUS_MEANING)).size).toBe(STATUSES.length);
  });
  it("Skip is the JEV reject (or your Skip action); Passed is only your pass; Rejected is only the employer", () => {
    expect(STATUS_MEANING.Skip).toMatch(/^Skipped by JEV .* or by your Skip action/);
    expect(STATUS_MEANING.Passed).toMatch(/You passed on it after a manual review/);
    expect(STATUS_MEANING.Rejected).toMatch(/^The employer rejected/);
    for (const s of ["Passed", "Rejected"] as const) expect(STATUS_MEANING[s]).not.toMatch(/JEV/);
  });
  it("names who wrote a history entry, and nothing for older entries", () => {
    expect(writerLabel("jev")).toBe("by JEV");
    expect(writerLabel("user")).toBe("by you");
    expect(writerLabel("import")).toBe("by a score import");
    expect(writerLabel("system")).toBe("by the system");
    expect(writerLabel(null)).toBeNull();
    expect(writerLabel(undefined)).toBeNull();
  });
});
