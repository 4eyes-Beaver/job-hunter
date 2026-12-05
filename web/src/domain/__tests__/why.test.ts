import { describe, expect, it } from "vitest";
import { shortReason, whyLine, whyParts } from "../why";

describe("Why line (finding 4)", () => {
  it("takes the first clause of the reason", () => {
    expect(shortReason("Core methods-analysis duties; banks roster employer.")).toBe("Core methods-analysis duties");
  });
  it("clips a long clause on a word edge with an ellipsis", () => {
    const s = shortReason("Builds and validates credit risk models for retail lending portfolios across the group", 40);
    expect(s).toBe("Builds and validates credit risk models…");
  });
  it("adds roster and fit level when the call has them", () => {
    expect(whyParts({ reason: "2 core duties", fsRoster: false, fitLevel: 3 })).toEqual(["2 core duties", "not on roster", "fit 3"]);
    expect(whyLine({ reason: "2 core duties", fsRoster: true, fitLevel: null })).toBe("2 core duties · on roster");
  });
  it("is empty when there is no reason and no facts", () => {
    expect(whyLine({ reason: "  " })).toBe("");
    expect(shortReason(null)).toBeNull();
  });
});
