import { describe, expect, it } from "vitest";
import { duration, resultLine, statusRows, timeline, unscoredCount, type TimelineEvent } from "@/domain/runs";

describe("unscoredCount", () => {
  it("reads the API's (none) group, the key a missing decision gets", () => {
    expect(unscoredCount({ accept: 11, reject: 808, unknown: 23, "(none)": 13264 })).toBe(13264);
    expect(unscoredCount({ accept: 1 })).toBe(0);
  });
});

describe("statusRows", () => {
  it("lists every status either side has, with the change and a total", () => {
    const rows = statusRows({ New: 842, Skip: 5758 }, { New: 23, Skip: 6566, "Pending Review": 11 });
    expect(rows).toEqual([
      { status: "Skip", before: 5758, after: 6566, change: 808 },
      { status: "New", before: 842, after: 23, change: -819 },
      { status: "Pending Review", before: 0, after: 11, change: 11 },
      { status: "Total", before: 6600, after: 6600, change: 0 },
    ]);
  });
});

describe("timeline", () => {
  const ev = (id: number, ts: string, step: string, level: TimelineEvent["level"] = "info"): TimelineEvent =>
    ({ id, ts: `2026-10-25T${ts}Z`, step, level, message: `${step} ${id}` });
  it("groups events by step in run order, takes the worst level and times each step to the next", () => {
    const steps = timeline([ev(1, "03:56:06", "start"), ev(2, "03:56:06", "scrape"), ev(3, "06:47:26", "scrape", "warn"),
      ev(4, "06:47:26", "pack"), ev(5, "06:47:27", "score"), ev(6, "06:49:08", "score"), ev(7, "06:49:09", "end")]);
    expect(steps.map((s) => [s.step, s.level, s.events.length, s.seconds])).toEqual([
      ["start", "info", 1, 0], ["scrape", "warn", 2, 10280], ["pack", "info", 1, 1], ["score", "info", 2, 102], ["end", "info", 1, 0]]);
  });
  it("is empty for a run without events", () => {
    expect(timeline([])).toEqual([]);
  });
});

describe("duration", () => {
  it("reads like a person writes it", () => {
    expect(duration(7)).toBe("7 s");
    expect(duration(245)).toBe("4 min 05 s");
    expect(duration(10278)).toBe("2 h 51 min");
  });
});

describe("resultLine", () => {
  const base = { state: "done", newJobs: 12, scored: 10, scoreTotal: 12, statusBefore: { "Pending Review": 3 }, statusAfter: { "Pending Review": 7 } };
  it("says what the run gave you: new jobs, scored, and jobs it put in Pending Review", () => {
    expect(resultLine(base)).toBe("Result: 12 new jobs · 10 of 12 scored · 4 to review");
  });
  it("reads 'So far' while live and 'Stopped' after a failure, and drops parts it cannot know", () => {
    expect(resultLine({ ...base, state: "scoring", scoreTotal: null, statusAfter: null })).toBe("So far: 12 new jobs");
    expect(resultLine({ ...base, state: "failed", newJobs: 1 })).toBe("Stopped: 1 new job · 10 of 12 scored · 4 to review");
  });
});
