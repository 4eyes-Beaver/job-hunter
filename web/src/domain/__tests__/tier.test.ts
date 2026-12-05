import { describe, expect, it } from "vitest";
import { isTier, matchTier, TIER_HIGH, TIER_MID } from "../tier";

const EDGES: [number | null, number | null, string][] = [
  [61, 61, "top"],
  [60, 61, "highlight"],
  [61, 60, "highlight"],
  [61, 0, "highlight"],
  [0, 61, "highlight"],
  [61, null, "highlight"],
  [60, 60, "review"],
  [41, 41, "review"],
  [40, 41, "below"],
  [41, 40, "below"],
  [40, 40, "below"],
  [null, null, "below"],
  [null, 50, "below"],
  [100, 100, "top"],
];

describe("matchTier", () => {
  it("uses the named limits", () => {
    expect([TIER_HIGH, TIER_MID]).toEqual([60, 40]);
  });
  it.each(EDGES)("anzsco %s, fit %s is %s", (a, f, tier) => {
    expect(matchTier(a, f)).toBe(tier);
  });
  it("checks the order: top before highlight before review", () => {
    expect(matchTier(90, 90)).toBe("top");
    expect(matchTier(90, 45)).toBe("highlight");
    expect(matchTier(45, 45)).toBe("review");
  });
  it("accepts only the four tier ids", () => {
    expect(isTier("top")).toBe(true);
    expect(isTier("great")).toBe(false);
  });
});

describe("tier in the register URL", async () => {
  const { chipsOf, compactSearch, parseRegisterSearch, toQuery } = await import("@/domain/filters");
  it("round-trips one tier and drops an unknown one", () => {
    const s = parseRegisterSearch({ tier: "highlight", sort: "tier" });
    expect(s.tier).toBe("highlight");
    expect(toQuery(s).tier).toEqual(["highlight"]);
    expect(toQuery(s).sort).toBe("tier");
    expect(compactSearch(s).tier).toBe("highlight");
    expect(chipsOf(s).find((c) => c.id === "tier")?.label).toBe("Tier: Highlight");
    expect(parseRegisterSearch({ tier: "great" }).tier).toBeNull();
    expect(toQuery(parseRegisterSearch({})).tier).toEqual([]);
  });
});
