import { describe, expect, it } from "vitest";
import {
  arrivedCount, breakdown, buildFlow, countsAt, FLOW_LOOK, FLOW_RESULTS, flowCalls, inFlight, legAt, scoreBins,
} from "../jevFlow";
import { bigBatch, mixedBatch } from "./jevFlowFixture";

const T = 0.55;
const flowOf = (rows = mixedBatch(), kind: "ad" | "canary" = "ad") => buildFlow(flowCalls(rows, kind), T);

describe("batch flow model", () => {
  it("takes one particle per ad decision of the kind, and skips fit rows and the other kind", () => {
    expect(flowCalls(mixedBatch(), "ad")).toHaveLength(10);
    expect(flowCalls(mixedBatch(), "canary")).toHaveLength(1);
  });

  it("maps every JEV outcome to a result box, so the totals are the batch", () => {
    const f = flowOf();
    expect(f.totals).toEqual({ accept: 3, borderline: 2, reject: 4, unknown: 1 });
    expect(Object.values(f.totals).reduce((a, b) => a + b, 0)).toBe(f.particles.length);
    expect(FLOW_RESULTS.map((r) => FLOW_LOOK[r].label)).toEqual(["Accept", "Borderline", "Rejected", "Unknown"]);
    expect(FLOW_LOOK.accept.cssVar).toBe("--ok");
    expect(FLOW_LOOK.borderline.cssVar).toBe("--amber");
    expect(FLOW_LOOK.reject.cssVar).toBe("--fail");
  });

  it("counts board calls, most calls first", () => {
    expect(flowOf().boards).toEqual([{ key: "indeed", calls: 5 }, { key: "seek", calls: 3 }, { key: "linkedin", calls: 2 }]);
  });

  it("starts at zero, only goes up, and ends exactly on the totals", () => {
    const f = flowOf();
    expect(countsAt(f, 0)).toEqual({ accept: 0, borderline: 0, reject: 0, unknown: 0 });
    let prev = 0;
    for (let s = 0; s <= 1.0001; s += 0.01) {
      const sum = Object.values(countsAt(f, s)).reduce((a, b) => a + b, 0);
      expect(sum).toBeGreaterThanOrEqual(prev);
      expect(sum).toBe(arrivedCount(f, s));
      prev = sum;
    }
    expect(countsAt(f, 1)).toEqual(f.totals);
    expect(arrivedCount(f, 1)).toBe(f.particles.length);
  });

  it("spreads the launches in time order, so the last particle lands at the end of the replay", () => {
    const f = flowOf();
    const arrives = f.particles.map((p) => p.arrive);
    expect(Math.max(...arrives)).toBeCloseTo(1, 9);
    expect(f.particles[0]?.launch).toBe(0);
    expect([...arrives].sort((a, b) => a - b)).toEqual(arrives);
    expect(countsAt(f, 0.999)).not.toEqual(f.totals);
  });

  it("moves a particle board -> hub -> result", () => {
    const p = flowOf().particles[0];
    if (!p) throw new Error("no particle");
    expect(legAt(p, p.launch + 0.01).leg).toBe("in");
    expect(legAt(p, p.launch + (p.arrive - p.launch) * 0.5).leg).toBe("hub");
    expect(legAt(p, p.launch + (p.arrive - p.launch) * 0.8).leg).toBe("out");
    expect(legAt(p, p.arrive).leg).toBe("done");
  });

  it("splits the results by board and bins the scores, with the calls that have no score apart", () => {
    const f = flowOf();
    const byBoard = breakdown(f.particles, (p) => p.call.source);
    expect(byBoard.find((b) => b.key === "indeed")).toMatchObject({ reject: 4, unknown: 1, total: 5 });
    const { bins, missing } = scoreBins(f.particles, "fit_score");
    expect(missing).toBe(1);
    expect(bins.reduce((a, b) => a + b.total, 0)).toBe(9);
    expect(bins[7]).toMatchObject({ key: "70–79", accept: 3 });
  });

  it("keeps a 3000-call batch exact and fast to step", () => {
    const f = buildFlow(flowCalls(bigBatch(3000), "ad"), T);
    expect(Object.values(f.totals).reduce((a, b) => a + b, 0)).toBe(3000);
    expect(countsAt(f, 1)).toEqual(f.totals);
    const t0 = performance.now();
    for (let i = 0; i <= 600; i++) { countsAt(f, i / 600); inFlight(f, i / 600); }
    expect(performance.now() - t0).toBeLessThan(1500);
  });
});
