import { describe, expect, it } from "vitest";
import type { Impact } from "@/api/types";
import { impactTiles, last4, nextFollowUp, trendText } from "../impact";

const weeks = (counts: number[]) => counts.map((count, i) => ({ week: `2026-08-${String(i + 1).padStart(2, "0")}`, count }));

const I: Impact = {
  applications_per_week: weeks([0, 0, 0, 0, 1, 2, 0, 1, 3, 2, 1, 0]),
  applied: 15, replied: 5, reply_rate: 5 / 15, interviews: 2, interview_rate: 2 / 15,
  days_to_decision_median: 18.9, days_to_decision_n: 30,
  jev_agreement: { n: 30, agree: 24, rate: 0.8, accept_but_passed: 6, reject_but_kept: 0 },
  target_per_week: 20, applied_this_week: 0,
};

describe("impact metrics (finding 8)", () => {
  it("compares the last 4 weeks with the 4 weeks before", () => {
    expect(last4(I.applications_per_week)).toEqual({ now: 6, before: 4 });
    expect(trendText(6, 4)).toBe("up from 4 in the 4 weeks before");
    expect(trendText(2, 4)).toBe("down from 4 in the 4 weeks before");
    expect(trendText(3, 3)).toBe("same as the 4 weeks before (3)");
  });
  it("gives one tile per metric with words, not only numbers", () => {
    const t = Object.fromEntries(impactTiles(I).map((x) => [x.id, x]));
    expect(t["reply-rate"]?.value).toBe("33%");
    expect(t["interview-rate"]?.sub).toBe("2 of 15 reached an interview");
    expect(t["jev-agreement"]?.value).toBe("80%");
    expect(t["jev-agreement"]?.sub).toContain("6 accepts you passed");
    expect(t["days-to-decision"]?.value).toBe("18.9");
  });
  it("shows a dash, not 0%, when there is nothing to count", () => {
    const empty: Impact = { ...I, applied: 0, replied: 0, reply_rate: null, interviews: 0, interview_rate: null,
      days_to_decision_median: null, days_to_decision_n: 0, jev_agreement: { n: 0, agree: 0, rate: null, accept_but_passed: 0, reject_but_kept: 0 } };
    const t = Object.fromEntries(impactTiles(empty).map((x) => [x.id, x]));
    expect([t["reply-rate"]?.value, t["jev-agreement"]?.value, t["days-to-decision"]?.value]).toEqual(["–", "–", "–"]);
  });
});

describe("follow-up (finding 11)", () => {
  it("the next follow-up is 7 days on, across a month end", () => {
    expect(nextFollowUp(new Date(2026, 9, 28))).toBe("2026-11-04");
    expect(nextFollowUp(new Date(2026, 9, 25), 14)).toBe("2026-11-08");
  });
});
