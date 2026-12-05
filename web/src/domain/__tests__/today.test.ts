import { describe, expect, it } from "vitest";
import { nothingToday, todayQueues, type TodayInput } from "@/domain/today";

const W = { decide: 0, decide_borderline: 0, triage: 0, follow_up: 0, interview: 0, follow_up_after_days: 7 };
const quiet: TodayInput = {
  work: W,
  lastRunFailed: false, scorerBlocked: false, dbProblems: 0,
};

describe("Today strip", () => {
  it("collapses to one line when nothing waits on you", () => {
    const qs = todayQueues(quiet);
    expect(qs.map((q) => q.id)).toEqual(["decide", "unblock", "follow_up"]);
    expect(nothingToday(qs)).toBe(true);
  });
  it("lists only lines with work, each a link to the rows it counts", () => {
    const qs = todayQueues({ ...quiet, work: { ...W, decide: 22, decide_borderline: 4, interview: 1 }, lastRunFailed: true });
    const [decide, unblock, follow] = qs;
    expect(decide?.lines.map((l) => l.text)).toEqual(["22 jobs in Pending review", "4 of them borderline (near the threshold)"]);
    expect(decide?.lines[1]?.link).toEqual({ to: "/register", search: { view: "all", status: "Pending Review", flag: "near_threshold" } });
    expect(unblock?.lines.map((l) => l.id)).toEqual(["unblock-run"]);
    expect(follow?.lines.map((l) => l.text)).toEqual(["1 interview to prepare"]);
    expect(nothingToday(qs)).toBe(false);
  });
  it("still shows Unblock when the counts did not load", () => {
    const qs = todayQueues({ ...quiet, work: null, scorerBlocked: true });
    expect(qs.flatMap((q) => q.lines.map((l) => l.id))).toEqual(["unblock-scorer"]);
  });
});
