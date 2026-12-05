import { describe, expect, it } from "vitest";
import { chipsOf, compactSearch, parseRegisterSearch, toQuery } from "../filters";
import { todayQueues } from "../today";

describe("flag filter (finding 7)", () => {
  it("keeps a known flag from the URL and sends it to the API", () => {
    const s = parseRegisterSearch({ flag: "near_threshold" });
    expect(s.flag).toBe("near_threshold");
    expect(toQuery(s).flag).toEqual(["near_threshold"]);
    expect(compactSearch(s).flag).toBe("near_threshold");
    expect(chipsOf(s).map((c) => c.label)).toContain("Check scoring: Near threshold, review");
  });
  it("drops an unknown flag, so a bad link shows every job", () => {
    const s = parseRegisterSearch({ flag: "nope" });
    expect(s.flag).toBeNull();
    expect(toQuery(s).flag).toEqual([]);
  });
  it("the Decide borderline line opens the near-threshold flag filter", () => {
    const W = { decide: 5, decide_borderline: 2, triage: 0, follow_up: 0, interview: 0, follow_up_after_days: 7 };
    const decide = todayQueues({ work: W, lastRunFailed: false, scorerBlocked: false, dbProblems: 0 }).find((q) => q.id === "decide");
    const line = decide?.lines.find((l) => l.id === "decide-borderline");
    expect(line && "search" in line.link ? line.link.search : null).toMatchObject({ flag: "near_threshold" });
  });
});
