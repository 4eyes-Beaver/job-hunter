import { describe, expect, it } from "vitest";
import type { Run, RunEvent } from "@/api/types";
import { AFTER, hourEvents, hourRun, T0 } from "./replayFixture";
import {
  buildTimeline, counterAt, DEFAULT_REPLAY_MS, frameAt, hms, lampAt, makeClock, nextStep, parseReplaySpeed, prevStep, REPLAY_SPEEDS, rescale, speedLabel, stepPositions,
  toReal, toReplay, type Timeline,
} from "@/domain/replay";

const tlOf = (run: Run, events: RunEvent[]): Timeline => {
  const tl = buildTimeline(run, events);
  if (!tl) throw new Error("no timeline");
  return tl;
};
const a = (tl: Timeline, sec: number): number => toReplay(tl.clock, T0 + sec * 1000);

describe("replay length", () => {
  it("is the picked speed (default 10 s), whatever the run's real length or event count", () => {
    expect(DEFAULT_REPLAY_MS).toBe(10_000);
    expect([...REPLAY_SPEEDS]).toEqual([5_000, 10_000, 20_000]);
    for (const real of [0, 500, 4_000, 3_600_000, 86_400_000]) {
      expect(makeClock(T0, T0 + real).length).toBe(10_000);
      expect(makeClock(T0, T0 + real, 5_000).length).toBe(5_000);
      expect(makeClock(T0, T0 + real, 20_000).length).toBe(20_000);
    }
    expect(tlOf(hourRun, hourEvents()).clock.length).toBe(10_000);
    expect(tlOf(hourRun, hourEvents().slice(0, 3)).clock.length).toBe(10_000);
    expect(buildTimeline(hourRun, hourEvents(), 20_000)?.clock.length).toBe(20_000);
  });
  it("parses a stored speed, and falls back to 10 s", () => {
    expect(parseReplaySpeed(5_000)).toBe(5_000);
    expect(parseReplaySpeed(20_000)).toBe(20_000);
    for (const bad of [undefined, null, "5000", 7_000, Number.NaN]) expect(parseReplaySpeed(bad)).toBe(10_000);
    expect(speedLabel(5_000)).toBe("5 s");
  });
  it("a speed change keeps the same share of the replay", () => {
    expect(rescale(2_500, 10_000, 20_000)).toBe(5_000);
    expect(rescale(5_000, 10_000, 5_000)).toBe(2_500);
    expect(rescale(10_000, 10_000, 5_000)).toBe(5_000);
    expect(rescale(3_000, 0, 5_000)).toBe(0);
  });
});

describe("time mapping", () => {
  const c = makeClock(T0, T0 + 3_600_000);
  it("maps real time in proportion: 1 h into 10 s", () => {
    expect(c.length).toBe(10_000);
    expect(toReplay(c, T0)).toBe(0);
    expect(toReplay(c, T0 + 1_800_000)).toBe(5_000);
    expect(toReplay(c, T0 + 360_000)).toBe(1_000);
    expect(toReplay(c, T0 + 3_600_000)).toBe(10_000);
  });
  it("clamps outside the run and never runs backwards", () => {
    expect(toReplay(c, T0 - 5_000)).toBe(0);
    expect(toReplay(c, T0 + 9_000_000)).toBe(10_000);
    let prev = -1;
    for (let t = T0 - 60_000; t <= T0 + 3_700_000; t += 37_000) {
      const r = toReplay(c, t);
      expect(r).toBeGreaterThanOrEqual(prev);
      expect(r).toBeLessThanOrEqual(c.length);
      prev = r;
    }
  });
  it("toReal undoes toReplay, and the clock label reads real time", () => {
    for (const t of [T0, T0 + 1, T0 + 2_232_000, T0 + 3_600_000]) expect(toReal(c, toReplay(c, t))).toBeCloseTo(t, 3);
    expect(hms(toReal(c, 6_200) - T0)).toBe("00:37:12");
    expect(hms(3_720_000)).toBe("01:02:00");
  });
});

describe("tweens and lamps", () => {
  it("a ramp moves linearly between its two times; a step jumps", () => {
    const c = { base: 10, ramps: [{ t0: 100, t1: 200, delta: 50 }, { t0: 300, t1: 300, delta: -5 }] };
    expect(counterAt(c, 0)).toBe(10);
    expect(counterAt(c, 150)).toBe(35);
    expect(counterAt(c, 200)).toBe(60);
    expect(counterAt(c, 299)).toBe(60);
    expect(counterAt(c, 300)).toBe(55);
  });
  it("a lamp is queued, running, then done or failed", () => {
    expect(lampAt(undefined, 5)).toBe("skipped");
    expect(lampAt({ start: 10, end: 20 }, 5)).toBe("queued");
    expect(lampAt({ start: 10, end: 20 }, 15)).toBe("running");
    expect(lampAt({ start: 10, end: 20 }, 20)).toBe("done");
    expect(lampAt({ start: 10, end: 20, failed: true }, 25)).toBe("failed");
    expect(lampAt({ start: 10, end: null }, 99)).toBe("running");
  });
});

describe("a 1 h run with replay times", () => {
  const tl = tlOf(hourRun, hourEvents());
  it("plays in 10 s and needs no estimate", () => {
    expect(tl.clock.length).toBe(10_000);
    expect(tl.estimated).toEqual([]);
    expect(tl.events.every((e) => !e.estimated)).toBe(true);
  });
  it("changes each lamp at its proportional time", () => {
    const lamp = (sec: number, id: string) => frameAt(tl, a(tl, sec)).lamps[id];
    expect(lamp(0, "scrape")).toBe("queued");
    expect(lamp(900, "scrape")).toBe("running");
    expect(lamp(900, "pack")).toBe("queued");
    expect(lamp(1820, "pack")).toBe("running");
    expect(lamp(1820, "scrape")).toBe("done");
    expect(lamp(2000, "lane1")).toBe("running");
    expect(lamp(2700, "lane1")).toBe("done");
    expect(lamp(2700, "lane2")).toBe("running");
    expect(lamp(3600, "lane2")).toBe("done");
    expect(frameAt(tl, a(tl, 1000)).cardsRunning).toBe(2);
    expect(frameAt(tl, a(tl, 1600)).cardsDone).toBe(1);
  });
  it("moves the counts in proportion between their logged values", () => {
    const v = (sec: number, id: string) => frameAt(tl, a(tl, sec)).values[id];
    expect(v(1, "scrape")).toBe(0);
    expect(v(751, "scrape")).toBe(Math.round(25 + 40 * (650 / 1700)));
    expect(v(1801, "scrape")).toBe(90);
    expect(v(1801, "dedupe")).toBe(60);
    expect(v(1850, "pack")).toBe(30);
    expect(v(2250, "lane1")).toBe(6);
    expect(v(0, "pending")).toBe(5);
    expect(v(2650, "pending")).toBe(5 + 8 + Math.round(6 * (800 / 1690)));
  });
  it("ends on the run's real status counts", () => {
    const end = frameAt(tl, tl.clock.length).values;
    expect(end.new).toBe(AFTER.New);
    expect(end.pending).toBe(AFTER["Pending Review"]);
    expect(end.skip).toBe(AFTER.Skip);
    expect(end.applied).toBe(AFTER.Applied);
    expect(end.noreply).toBe(AFTER["No Reply after applied"]);
    expect(end.register).toBe(Object.values(AFTER).reduce((x, y) => x + y, 0));
  });
  it("counts that only grow never step back on the way", () => {
    for (const id of ["scrape", "dedupe", "pack", "lane1", "lane2", "pending", "skip", "register"]) {
      let prev = -Infinity;
      for (let r = 0; r <= tl.clock.length; r += 50) {
        const x = frameAt(tl, r).values[id] ?? 0;
        expect(x, `${id} at ${r}`).toBeGreaterThanOrEqual(prev);
        prev = x;
      }
    }
  });
  it("walks the console in order and steps line by line", () => {
    let prev = -1;
    for (let r = 0; r <= tl.clock.length; r += 100) {
      const c = frameAt(tl, r).cursor;
      expect(c).toBeGreaterThanOrEqual(prev);
      prev = c;
    }
    expect(frameAt(tl, tl.clock.length).cursor).toBe(tl.events.length - 1);
    const steps = stepPositions(tl);
    expect(steps[0]).toBe(0);
    expect(steps[steps.length - 1]).toBe(10_000);
    expect(nextStep(steps, 0)).toBe(steps[1]);
    expect(prevStep(steps, steps[2] ?? 0)).toBe(steps[1]);
  });
});

describe("runs without the replay times", () => {
  it("a log from before the replay fields gives an estimated timeline from the times it has", () => {
    const tl = tlOf(hourRun, hourEvents({ stamps: false }));
    expect(tl.clock.length).toBe(10_000);
    expect(tl.estimated.join(" ")).toMatch(/step start/);
    expect(tl.estimated.join(" ")).toMatch(/Card start times/);
    expect(tl.estimated.join(" ")).toMatch(/Pack finish times/);
    expect(tl.cards.map((c) => (c.span.start ?? 0) - T0)).toEqual([1_000, 101_000]);
    expect(frameAt(tl, tl.clock.length).values.pending).toBe(AFTER["Pending Review"]);
  });
  it("a run with no events is rebuilt from its run record, every line marked est.", () => {
    const tl = tlOf(hourRun, []);
    expect(tl.estimated[0]).toMatch(/older than run_events/);
    expect(tl.events.length).toBeGreaterThan(2);
    expect(tl.events.every((e) => e.estimated)).toBe(true);
    expect(tl.spans.lane1?.start).toBe(T0 + 1_900_000);
    expect(tl.cards.map((c) => c.span.end)).toEqual([T0 + 1_500_000, T0 + 1_700_000]);
    expect(tl.counters.lane1).toBeUndefined();
    expect(frameAt(tl, tl.clock.length).values.pending).toBe(AFTER["Pending Review"]);
  });
  it("a failed step ends in a failed lamp", () => {
    const failed: Run = { ...hourRun, state: "failed", failed_step: "scoring", status_after: undefined };
    const tl = tlOf(failed, hourEvents().filter((e) => e.step !== "score" || e.message.startsWith("step")));
    const end = frameAt(tl, tl.clock.length);
    expect(end.lamps.lane1).toBe("failed");
    expect(end.lamps.pack).toBe("done");
  });
  it("a run with no start time has no timeline", () => {
    expect(buildTimeline({ ...hourRun, started_at: "", finished_at: null, updated_at: "" }, [])).toBeNull();
  });
});
