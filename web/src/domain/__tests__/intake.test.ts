import { describe, expect, it } from "vitest";
import { intakeSummary, intakeTone } from "@/domain/intake";

describe("intakeTone", () => {
  it("marks a scored link ok, a failed one fail, and an undecided one warn", () => {
    expect(intakeTone("scored")).toBe("ok");
    expect(intakeTone("fetch_failed")).toBe("fail");
    expect(intakeTone("rejected")).toBe("fail");
    expect(intakeTone("registered")).toBe("quiet");
    expect(intakeTone("something_new")).toBe("warn");
  });
});

describe("intakeSummary", () => {
  it("counts the outcomes in plain words", () => {
    expect(intakeSummary(["scored", "known"])).toBe("2 links: 1 scored, 1 already known.");
    expect(intakeSummary(["registered"])).toBe("1 link: 1 registered, not scored.");
  });

  it("says so when nothing was read", () => {
    expect(intakeSummary([])).toBe("No links were read.");
  });
});
