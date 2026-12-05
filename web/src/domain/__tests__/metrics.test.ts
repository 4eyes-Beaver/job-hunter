import { describe, expect, it } from "vitest";
import { barRows, fmtInt, fmtPct, fmtTick, funnelSteps } from "@/domain/metrics";

describe("formats", () => {
  it("formats integers, percents and ticks", () => {
    expect(fmtInt(24156)).toBe("24,156");
    expect(fmtInt(null)).toBe("–");
    expect(fmtPct(0.4831)).toBe("48%");
    expect(fmtPct(0.0234)).toBe("2.3%");
    expect(fmtPct(0)).toBe("0%");
    expect(fmtPct(3 / 24156)).toBe("<0.1%");
    expect(fmtPct(null)).toBe("–");
    expect(fmtTick(14000)).toBe("14k");
    expect(fmtTick(3500)).toBe("3.5k");
    expect(fmtTick(28)).toBe("28");
  });
});

describe("funnelSteps", () => {
  it("gives the conversion from the step before", () => {
    const s = funnelSteps({ total: 24156, scored: 12031, accepted: 360, applied: 128, interview: 3 });
    expect(s[0]).toMatchObject({ label: "In view", value: "24,156", conv: null });
    expect(s[1]).toMatchObject({ conv: "50%", convTitle: "12,031 of 24,156 in view" });
    expect(s[4]?.conv).toBe("2.3%");
  });
  it("shows a dash when the step before is empty", () => {
    expect(funnelSteps({ total: 0, scored: 0, accepted: 0, applied: 0, interview: 0 })[1]?.conv).toBe("–");
  });
});

describe("barRows", () => {
  it("ranks, shares and folds the tail into Other", () => {
    const rows = barRows([{ key: "a", n: 1 }, { key: "b", n: 6 }, { key: "c", n: 2 }, { key: "d", n: 1 }], 2);
    expect(rows.map((r) => r.key)).toEqual(["b", "c", "Other"]);
    expect(rows[0]).toMatchObject({ share: "60%", width: 100 });
    expect(rows[2]?.n).toBe(2);
  });
  it("keeps tiny rows visible", () => {
    expect(barRows([{ key: "big", n: 18000 }, { key: "tiny", n: 3 }])[1]?.width).toBe(1);
  });
});
