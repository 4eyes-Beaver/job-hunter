import { describe, expect, it } from "vitest";
import type { JevCall } from "@/api/types";
import {
  batchRows, compactHistorySearch, emptyColumns, hidesRejects, historyLinkFor, inputCards, NEAR, outcomeOf, outcomeRows, parseHistorySearch,
  percentile, replay, REPLAY_IDLE, rowCentres, summarise, timeline, wire, type Replay, type ReplayEvent,
  pageOf, toggleSort, withPage,
} from "../history";

const T = 0.55;

function call(over: Partial<JevCall> = {}): JevCall {
  return {
    id: 1, run_id: "20261025_005048_667b", base_url: "https://x/1", ref_id: "1", call_kind: "ad", question_set: "ad",
    attempt: 1, model: "jev-1.14.0", request_hash: "abc", answers: {}, choice_probs: {}, title: "Process analyst",
    company: "Bank", source: "seek", category: "banks", desc_chars: 1800, desc_truncated: false, fs_roster: true,
    decision: "accept", reason: null, anzsco_score: 70, fit_level: 2.6, fit_score: 65, tier: "top", deciding_p: 0.9,
    deciding_question: "anzsco_t5", latency_ms: 150, tokens: 2500, error_category: "", origin: "scorer",
    created_at: "2026-10-25T00:50:48.100+00:00", flags: [], ...over,
  };
}

describe("outcomeOf", () => {
  it.each([
    ["accept far from the line", call({ deciding_p: 0.9 }), "accept"],
    ["accept within NEAR of the line is borderline", call({ deciding_p: 0.61 }), "borderline"],
    ["accept just past NEAR is accept (abs > band, as run_health.py)", call({ deciding_p: 0.63 }), "accept"],
    ["reject just under the line is borderline", call({ decision: "reject", deciding_p: 0.5, deciding_question: "ex_ict" }), "borderline"],
    ["reject far from the line", call({ decision: "reject", deciding_p: 0.95, deciding_question: "ex_ict" }), "reject"],
    ["a family reject is never borderline", call({ decision: "reject", deciding_p: 0.56, deciding_question: "family" }), "reject"],
    ["a failed call is unknown", call({ error_category: "timeout", decision: null }), "unknown"],
    ["no decision is unknown", call({ decision: "unknown", deciding_p: null }), "unknown"],
  ] as const)("%s", (_n, c, want) => {
    expect(outcomeOf(c, T)).toBe(want);
  });
  it("uses the same 0.07 limit as the review_near_threshold check", () => {
    expect(NEAR).toBe(0.07);
    expect(outcomeOf(call({ deciding_p: 0.6201 }), T)).toBe("accept");
  });
});

describe("History URL", () => {
  it("parses only valid values and round-trips through compact", () => {
    const s = parseHistorySearch({ run: "20261025_005048_667b", kind: "canary", outcome: "borderline", tier: "top", error: "any", sort: "latency", rejects: "1" });
    expect(parseHistorySearch(compactHistorySearch(s))).toEqual(s);
    expect(parseHistorySearch({ run: "x; drop", outcome: "maybe", sort: "nope", kind: "fit" })).toEqual(
      { run: null, kind: "ad", outcome: null, tier: null, error: null, sort: "fit", order: "desc", page: 1, rejects: false, tab: "calls" });
    expect(compactHistorySearch(parseHistorySearch({ sort: "time" }))).toEqual({ sort: "time" });
    expect(compactHistorySearch(parseHistorySearch({}))).toEqual({});
  });
  it("keeps the Calls tab as the default and the Batch flow tab in the URL", () => {
    expect(parseHistorySearch({}).tab).toBe("calls");
    expect(parseHistorySearch({ tab: "nope" }).tab).toBe("calls");
    const flow = parseHistorySearch({ run: "20261025_005048_667b", tab: "flow" });
    expect(compactHistorySearch(flow)).toEqual({ run: "20261025_005048_667b", tab: "flow" });
    expect(parseHistorySearch(compactHistorySearch(flow))).toEqual(flow);
  });
  it("links the health checks that a History view explains", () => {
    expect(historyLinkFor("jev_errors", "r")).toEqual({ run: "r", error: "any" });
    expect(historyLinkFor("review_near_threshold", "r")).toEqual({ run: "r", outcome: "borderline" });
    expect(historyLinkFor("canary", "r")).toEqual({ run: "r", kind: "canary" });
    expect(historyLinkFor("latency_p95", "r")).toEqual({ run: "r", rejects: "1", sort: "latency" });
    expect(historyLinkFor("trace_archive", "r")).toBeNull();
  });
});

describe("batch", () => {
  const calls = [
    call({ id: 1, latency_ms: 100 }),
    call({ id: 2, question_set: "fit", call_kind: "fit" }),
    call({ id: 3, decision: "reject", deciding_p: 0.5, deciding_question: "ex_ict", anzsco_score: 30, fit_score: 50, latency_ms: 300 }),
    call({ id: 4, error_category: "rate_limit", decision: null, latency_ms: 5, anzsco_score: null, fit_score: null }),
    call({ id: 5, call_kind: "canary", latency_ms: 200 }),
  ];
  const all = parseHistorySearch({ rejects: "1" });
  it("shows only Accept and Borderline by default, best fit first", () => {
    const def = parseHistorySearch({});
    expect(hidesRejects(def)).toBe(true);
    const more = [...calls, call({ id: 6, fit_score: 90, anzsco_score: 40 }), call({ id: 7, decision: "reject", deciding_p: 0.95, deciding_question: "ex_ict" })];
    expect(batchRows(more, def, T).map((r) => r.call.id)).toEqual([6, 1, 3]);
    expect(batchRows(more, { ...def, rejects: true }, T).map((r) => r.call.id)).toContain(7);
    expect(hidesRejects({ ...def, outcome: "reject" })).toBe(false);
    expect(hidesRejects({ ...def, error: "any" })).toBe(false);
    expect(hidesRejects({ ...def, kind: "canary" })).toBe(false);
  });
  it("hides a column that would show a dash on every row", () => {
    const rows = batchRows([call({ id: 1 }), call({ id: 2 })], all, T);
    expect([...emptyColumns(rows)].sort()).toEqual(["error", "flags"]);
    const rich = batchRows([call({ id: 1, error_category: "timeout", decision: null }), call({ id: 2, attempt: 2 })], all, T);
    expect(emptyColumns(rich).size).toBe(0);
  });
  it("keeps one ad row per call and drops fit calls and canary", () => {
    expect(batchRows(calls, all, T).map((r) => r.call.id)).toEqual([1, 3, 4]);
    expect(batchRows(calls, { ...all, kind: "canary" }, T).map((r) => r.call.id)).toEqual([5]);
  });
  it("filters by outcome, tier and error and sorts missing values last", () => {
    expect(batchRows(calls, { ...all, outcome: "borderline" }, T).map((r) => r.call.id)).toEqual([3]);
    expect(batchRows(calls, { ...all, tier: "top" }, T).map((r) => r.call.id)).toEqual([1]);
    expect(batchRows(calls, { ...all, error: "any" }, T).map((r) => r.call.id)).toEqual([4]);
    expect(batchRows(calls, { ...all, sort: "anzsco" }, T).map((r) => r.call.id)).toEqual([1, 3, 4]);
    expect(batchRows(calls, { ...all, sort: "latency" }, T).map((r) => r.call.id)).toEqual([3, 1, 4]);
  });
  it("sorts both ways and keeps a missing value last in either order (finding 17)", () => {
    const down = batchRows(calls, { ...all, sort: "anzsco", order: "desc" }, T).map((r) => r.call.anzsco_score);
    const up = batchRows(calls, { ...all, sort: "anzsco", order: "asc" }, T).map((r) => r.call.anzsco_score);
    const known = (xs: (number | null)[]) => xs.filter((x): x is number => x !== null);
    expect(known(up)).toEqual([...known(down)].reverse());
    expect(up.at(-1) === null).toBe(down.at(-1) === null);
  });
  it("a header click flips the same column and starts a new column in its default order on page 1", () => {
    const s = { ...all, page: 3 };
    expect(toggleSort(s, "fit")).toMatchObject({ sort: "fit", order: s.order === "asc" ? "desc" : "asc", page: 1 });
    expect(toggleSort(s, "time")).toMatchObject({ sort: "time", order: "asc", page: 1 });
    expect(toggleSort(toggleSort(s, "latency"), "latency")).toMatchObject({ sort: "latency", order: "asc" });
  });
  it("pages rows and clamps a page past the end", () => {
    const xs = Array.from({ length: 250 }, (_, i) => i);
    expect(pageOf(xs, 1)).toMatchObject({ page: 1, pages: 3, from: 1, to: 100, total: 250 });
    expect(pageOf(xs, 3).rows).toHaveLength(50);
    expect(pageOf(xs, 9)).toMatchObject({ page: 3, from: 201, to: 250 });
    expect(pageOf([], 1)).toMatchObject({ page: 1, pages: 1, from: 0, to: 0 });
    expect(compactHistorySearch(parseHistorySearch({ page: "2", order: "asc" }))).toEqual({ page: "2", order: "asc" });
    const on3 = { ...all, page: 3 };
    expect(withPage(on3, { ...on3, page: 4 }).page).toBe(4);
    expect(withPage(on3, { ...on3, outcome: "accept" }).page).toBe(1);
  });
  it("summarises outcomes, tiers of working calls, errors and latency", () => {
    const s = summarise(batchRows(calls, all, T));
    expect(s.outcomes).toEqual({ accept: 1, borderline: 1, reject: 0, unknown: 1 });
    expect(s.tiers).toEqual({ top: 1, highlight: 0, review: 0, below: 1 });
    expect([s.errors, s.p50, s.p95]).toEqual([1, 100, 300]);
  });
  it("percentile is nearest rank", () => {
    expect(percentile([], 0.5)).toBeNull();
    expect(percentile([5, 1, 3, 2, 4], 0.5)).toBe(3);
    expect(percentile(Array.from({ length: 20 }, (_, i) => i + 1), 0.95)).toBe(19);
  });
});

describe("diagram", () => {
  it("has four input cards and flags a cut description", () => {
    const cards = inputCards(call({ desc_truncated: true }), false);
    expect(cards.map((c) => c.title)).toEqual(["role", "source", "description", "fs roster"]);
    expect(cards[2]).toMatchObject({ value: "1,800 chars", warn: true });
    expect(inputCards(call(), true)[2]?.note).toMatch(/may be cut/);
  });
  it("marks exactly one winner and shows its deciding p only", () => {
    const rows = outcomeRows(call({ deciding_p: 0.6 }), T);
    const dec = rows.flatMap((r) => (r.kind === "decision" ? [r] : []));
    expect(dec.filter((r) => r.winner).map((r) => [r.outcome, r.p])).toEqual([["borderline", 0.6]]);
    expect(dec.filter((r) => !r.winner).every((r) => r.p === null)).toBe(true);
    expect(rows.at(-1)).toEqual({ kind: "tier", tier: "top" });
  });
  it("draws a wire with flat ends and spaces rows evenly", () => {
    expect(wire(0, 10, 100, 50)).toBe("M0 10 C50 10 50 50 100 50");
    expect(rowCentres(4, 0, 400)).toEqual([50, 150, 250, 350]);
  });
});

it("timeline is oldest first, skips failed and fit calls and shows the ANZSCO shift", () => {
  const t = timeline([
    call({ id: 9, run_id: "b", created_at: "2026-10-25T02:00:00", anzsco_score: 64 }),
    call({ id: 8, run_id: "a", created_at: "2026-10-25T01:00:00", anzsco_score: 70 }),
    call({ id: 7, run_id: "b", question_set: "fit" }),
    call({ id: 6, run_id: "b", error_category: "timeout" }),
  ], T);
  expect(t.map((p) => [p.run, p.shift])).toEqual([["a", null], ["b", -6]]);
});

describe("replay", () => {
  const run = (events: ReplayEvent[], size = 3, from: Replay = REPLAY_IDLE): Replay =>
    events.reduce((s, e) => replay(s, e, size), from);
  it("plays through the batch and pauses on the last call", () => {
    expect(run([{ type: "play" }])).toEqual({ mode: "playing", index: 0 });
    expect(run([{ type: "play" }, { type: "tick" }, { type: "tick" }])).toEqual({ mode: "playing", index: 2 });
    expect(run([{ type: "play" }, { type: "tick" }, { type: "tick" }, { type: "tick" }])).toEqual({ mode: "paused", index: 2 });
  });
  it("ignores a tick after Pause and resumes where it paused", () => {
    const paused = run([{ type: "play" }, { type: "tick" }, { type: "pause" }, { type: "tick" }]);
    expect(paused).toEqual({ mode: "paused", index: 1 });
    expect(replay(paused, { type: "play" }, 3)).toEqual({ mode: "playing", index: 1 });
  });
  it("Play at the end starts again; Stop goes idle", () => {
    expect(replay({ mode: "paused", index: 2 }, { type: "play" }, 3)).toEqual({ mode: "playing", index: 0 });
    expect(replay({ mode: "playing", index: 1 }, { type: "stop" }, 3)).toEqual(REPLAY_IDLE);
  });
  it("steps stay inside the batch", () => {
    expect(run([{ type: "step", by: -1 }])).toEqual({ mode: "paused", index: 2 });
    expect(run([{ type: "step", by: 1 }, { type: "step", by: -1 }])).toEqual({ mode: "paused", index: 0 });
  });
  it("a batch that shrinks pulls the index back, and an empty batch is idle", () => {
    expect(replay({ mode: "paused", index: 2 }, { type: "resize" }, 2)).toEqual({ mode: "paused", index: 1 });
    expect(replay({ mode: "playing", index: 2 }, { type: "tick" }, 0)).toEqual(REPLAY_IDLE);
  });
});
