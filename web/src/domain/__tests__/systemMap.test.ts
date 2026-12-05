import { describe, expect, it } from "vitest";
import type { Run, RunEvent } from "@/api/types";
import { countText, EDGES, laneCount, MAX_LABEL_CHARS, NODE_W, NODES, nodeById, nodeLabel, nodesForEvent, parseMapSearch } from "@/domain/systemMap";
import { parseRunsSearch } from "@/domain/runs";

const ev = (id: number, ts: string, step: string, counts: RunEvent["counts"] = {}, level: RunEvent["level"] = "info"): RunEvent =>
  ({ id, ts: `2026-10-25T${ts}Z`, step, level, message: `${step} ${id}`, counts });
const run = { packs: ["p1", "p2"] };

describe("system map registry", () => {
  it("has unique node ids and every edge joins two nodes", () => {
    const ids = NODES.map((n) => n.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const e of EDGES) {
      expect(nodeById(e.from), e.from).toBeDefined();
      expect(nodeById(e.to), e.to).toBeDefined();
    }
  });
  it("shows '-' with a reason when the API has no field", () => {
    const roster = nodeById("roster")?.count({});
    expect(roster?.value).toBeNull();
    expect(roster?.missing).toMatch(/roster/);
    expect(countText({ value: null, sub: "" })).toBe("-");
    expect(countText({ value: 1234, sub: "" })).toBe("1,234");
  });
});

describe("nodesForEvent", () => {
  it("lights the nodes each run step touches", () => {
    expect(nodesForEvent(ev(1, "00:00:00", "start"))).toEqual(["cards"]);
    expect(nodesForEvent(ev(2, "00:00:01", "scrape", { card: "risk", duplicates: 2 }))).toEqual(["scrape", "dedupe", "register"]);
    expect(nodesForEvent(ev(3, "00:00:02", "pack", { packed: 40 }))).toEqual(["new", "pack"]);
    expect(nodesForEvent(ev(4, "00:00:03", "score", { pack: "p2" }), run)).toEqual(["lane2"]);
    expect(nodesForEvent(ev(5, "00:00:04", "import", { pack: "p1" }), run)).toEqual(["lane1", "pending", "skip"]);
    expect(nodesForEvent(ev(6, "00:00:05", "status", { moved: 3 }))).toEqual(["follow", "noreply"]);
    expect(nodesForEvent(ev(7, "00:00:06", "health"))).toEqual(["canary"]);
    expect(nodesForEvent(ev(8, "00:00:07", "mystery"))).toEqual([]);
  });
});

describe("laneCount", () => {
  it("reads scored and packed from the lane's score event", () => {
    expect(laneCount({}, 0).value).toBeNull();
    const d = { run: { ...baseRun, packs: ["p1"] }, events: [ev(1, "00:00:00", "score", { pack: "p1", scored: 18, packed: 20 })] };
    expect(laneCount(d, 0)).toMatchObject({ value: 18, sub: "18 of 20 scored" });
    expect(laneCount(d, 1)).toMatchObject({ value: 0, dim: true });
  });
});

describe("node layout", () => {
  it("every node has one width, a label that fits, and no overlap with its row neighbours", () => {
    for (const n of NODES) {
      expect(n.w, n.id).toBe(NODE_W);
      expect(nodeLabel(n).length, n.id).toBeLessThanOrEqual(MAX_LABEL_CHARS);
    }
    for (const a of NODES) for (const b of NODES) {
      if (a === b || a.stage !== b.stage) continue;
      expect(Math.abs(a.x - b.x), `${a.id} / ${b.id}`).toBeGreaterThanOrEqual(NODE_W + 20);
    }
  });
  it("shows EFCareer for eFinancialCareers and cuts any long label with an ellipsis", () => {
    const efc = nodeById("efinancialcareers");
    expect(efc && nodeLabel(efc)).toBe("EFCareer");
    expect(efc?.label).toBe("eFinancialCareers");
    expect(nodeLabel({ label: "A very long node label" })).toBe("A very long n…");
  });
});

describe("URL params", () => {
  it("parses the map and runs params and drops bad values", () => {
    expect(parseMapSearch({ replay: "1", node: "scrape", run: "20261026_093214_h0ur" })).toEqual({ replay: true, node: "scrape", run: "20261026_093214_h0ur" });
    expect(parseMapSearch({ node: "nope", run: "../x" })).toEqual({ replay: false, node: null, run: null });
    expect(parseRunsSearch({ new: "score", run: "20261025_0356" })).toEqual({ new: "score", run: "20261025_0356" });
    expect(parseRunsSearch({ new: "x", run: "../etc" })).toEqual({ new: null, run: null });
  });
});

const baseRun: Run = {
  run_id: "r1", state: "done", owner_alive: false, started_at: "2026-10-25T00:00:00Z", updated_at: "2026-10-25T00:10:00Z",
  finished_at: null, error: null, failed_step: null, options: {}, promoted_no_reply: 0,
  streams: {}, packs: [], packed_jobs: 0, scoring: null, health: null, checks_warn: 0, checks_fail: 0,
};
