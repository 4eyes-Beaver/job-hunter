import type { Run, RunEvent } from "@/api/types";

export const T0 = Date.parse("2026-10-26T09:00:00Z");
export const at = (sec: number): string => new Date(T0 + sec * 1000).toISOString().replace(".000Z", "+00:00");
let id = 0;
const ev = (sec: number, step: string, message: string, counts: RunEvent["counts"] = {}, level: RunEvent["level"] = "info"): RunEvent =>
  ({ id: ++id, ts: at(sec), step, level, message, counts });

export const BEFORE = { New: 10, "Pending Review": 5, Skip: 20, Applied: 4, "No Reply after applied": 1 };
export const AFTER = { New: 12, "Pending Review": 19, Skip: 34, Applied: 3, "No Reply after applied": 2 };

export const hourRun: Run = {
  run_id: "20261026_090000_h0ur", state: "done", owner_alive: false, started_at: at(0), updated_at: at(3600), finished_at: at(3600),
  error: null, failed_step: null, options: { categories: ["risk", "data"], parallel: 2 }, promoted_no_reply: 1,
  streams: { risk: { state: "ok", attempts: 1, new_jobs: 20, seconds: 1500, found: 50, duplicates: 30, log: null, progress: {} }, data: { state: "ok", attempts: 1, new_jobs: 10, seconds: 1700, found: 40, duplicates: 30, log: null, progress: {} } },
  packs: ["p1", "p2"], packed_jobs: 30, scoring: { state: "done", imported_jobs: 28, seconds: 1700 }, health: "ok", checks_warn: 0, checks_fail: 0,
  status_before: BEFORE, status_after: AFTER,
};
export const hourEvents = (opts: { stamps: boolean } = { stamps: true }): RunEvent[] => [
  ev(0, "start", "run started", { status_before: BEFORE }),
  ev(0, "status", "1 Applied job(s) moved to No Reply after applied", { moved: 1 }),
  ...(opts.stamps ? [ev(1, "scrape", "step scraping started")] : []),
  ev(1, "scrape", "scraping 2 card(s)", { cards: ["risk", "data"] }),
  ev(1501, "scrape", "risk: found 50", { card: "risk", attempt: 1, rc: 0, found: 50, inserted: 20, duplicates: 30, seconds: 1500, ...(opts.stamps ? { started_at: at(1) } : {}) }),
  ev(1801, "scrape", "data: found 40", { card: "data", attempt: 1, rc: 0, found: 40, inserted: 10, duplicates: 30, seconds: 1700, ...(opts.stamps ? { started_at: at(101) } : {}) }),
  ...(opts.stamps ? [ev(1801, "pack", "step exporting started")] : []),
  ev(1850, "pack", "packed 30 job(s) in 2 pack(s)", { packed: 30, packs: ["p1", "p2"] }),
  ...(opts.stamps ? [ev(1850, "score", "step scoring started")] : []),
  ev(3550, "score", "p1 scored", { pack: "p1", packed: 14, scored: 12, decisions: { accept: 8, reject: 4, unknown: 0 }, errors: 0, ...(opts.stamps ? { done_at: at(2650) } : {}) }),
  ev(3550, "score", "p2 scored", { pack: "p2", packed: 16, scored: 16, decisions: { accept: 6, reject: 10, unknown: 0 }, errors: 0, ...(opts.stamps ? { done_at: at(3540) } : {}) }),
  ev(3560, "import", "imported 28", { imported: 28 }),
  ev(3600, "status", "before and after", { before: BEFORE, after: AFTER }),
  ev(3600, "end", "run done"),
];

