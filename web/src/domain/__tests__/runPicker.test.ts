import { describe, expect, it } from "vitest";
import type { Run } from "@/api/types";
import { filterRuns, formatDuration, keyCount, matchesRun, mergeRuns, runSeconds, runType, sydneyLabel } from "@/domain/runPicker";

const run = (o: Partial<Run> & Pick<Run, "run_id" | "started_at">): Run => ({
  state: "done", owner_alive: false, updated_at: o.started_at, finished_at: null, error: null, failed_step: null,
  options: { categories: ["risk"] }, promoted_no_reply: 0, streams: {}, packs: [], packed_jobs: 0, scoring: null, health: null,
  checks_warn: 0, checks_fail: 0, ...o,
});

const hour = run({ run_id: "20261026_093214_h0ur", started_at: "2026-10-26T09:32:14+00:00", finished_at: "2026-10-26T10:33:50+00:00",
  streams: { risk: { state: "ok", attempts: 1, new_jobs: 31, seconds: 100, found: 0, duplicates: 0, log: null, progress: {} }, data: { state: "ok", attempts: 1, new_jobs: 4, seconds: 1, found: 0, duplicates: 0, log: null, progress: {} } } });
const late = run({ run_id: "20261025_133000_late", started_at: "2026-10-25T13:30:00+00:00", finished_at: "2026-10-25T13:31:07+00:00",
  state: "failed", options: { categories: [] }, scoring: { imported_jobs: 18 } });
const scoreOnly = run({ run_id: "20261020_010000_so", started_at: "2026-10-20T01:00:00+00:00", options: { categories: [] }, packed_jobs: 7 });

describe("run labels", () => {
  it("names the run type, duration, key count and Sydney time", () => {
    expect(runType(hour)).toBe("Scrape + score");
    expect(runType(late)).toBe("Score only");
    expect(formatDuration(runSeconds(hour))).toBe("1 h 01 m");
    expect(formatDuration(1867)).toBe("31 m 07 s");
    expect(formatDuration(42)).toBe("42 s");
    expect(formatDuration(null)).toBe("—");
    expect(keyCount(hour)).toBe("+35 new");
    expect(keyCount(late)).toBe("18 scored");
    expect(keyCount(scoreOnly)).toBe("7 scored");
    expect(sydneyLabel(hour.started_at)).toBe("Mon 26 Oct, 20:32 AEDT");
    expect(sydneyLabel(late.started_at)).toBe("Mon 26 Oct, 00:30 AEDT");
  });
});

describe("run search", () => {
  it.each([
    ["h0ur", ["20261026_093214_h0ur"]],
    ["FAILED", ["20261025_133000_late"]],
    ["score only", ["20261025_133000_late", "20261020_010000_so"]],
    ["scrape score", ["20261026_093214_h0ur"]],
    ["26/10", ["20261026_093214_h0ur", "20261025_133000_late"]],
    ["25/10", ["20261025_133000_late"]],
    ["26 oct 20:32", ["20261026_093214_h0ur"]],
    ["2026-10-26 20:32", ["20261026_093214_h0ur"]],
    ["monday", ["20261026_093214_h0ur", "20261025_133000_late"]],
    ["", ["20261026_093214_h0ur", "20261025_133000_late", "20261020_010000_so"]],
    ["nothing-like-this", []],
  ])("%s", (q, ids) => {
    expect(filterRuns([hour, late, scoreOnly], q).map((r) => r.run_id)).toEqual(ids);
  });
  it("needs every word to match", () => {
    expect(matchesRun(late, "failed 26/10")).toBe(true);
    expect(matchesRun(late, "failed 20/10")).toBe(false);
  });
  it("merges server and loaded runs newest first, without repeats", () => {
    expect(mergeRuns([scoreOnly, hour], [hour, late], undefined).map((r) => r.run_id)).toEqual(["20261026_093214_h0ur", "20261025_133000_late", "20261020_010000_so"]);
  });
});
