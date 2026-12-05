import type { Run, RunEvent } from "@/api/types";
import { nodesForEvent, type NodeId } from "./systemMap";

export const REPLAY_SPEEDS = [5_000, 10_000, 20_000] as const;
export type ReplaySpeed = (typeof REPLAY_SPEEDS)[number];
export const DEFAULT_REPLAY_MS: ReplaySpeed = 10_000;

export function parseReplaySpeed(v: unknown): ReplaySpeed {
  return REPLAY_SPEEDS.find((s) => s === v) ?? DEFAULT_REPLAY_MS;
}

export const speedLabel = (ms: number): string => `${Math.round(ms / 1000)} s`;

export function rescale(at: number, fromLength: number, toLength: number): number {
  if (!(fromLength > 0)) return 0;
  return Math.min(toLength, Math.max(0, (at / fromLength) * toLength));
}

const clamp = (x: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, x));

export type Clock = { start: number; end: number; length: number };

export function makeClock(start: number, end: number, length: number = DEFAULT_REPLAY_MS): Clock {
  const real = Math.max(0, end - start);
  return { start, end: start + real, length: length > 0 ? length : DEFAULT_REPLAY_MS };
}

export function toReplay(c: Clock, t: number): number {
  const real = c.end - c.start;
  if (real <= 0) return t >= c.start ? c.length : 0;
  return clamp(((t - c.start) / real) * c.length, 0, c.length);
}

export function toReal(c: Clock, replayMs: number): number {
  return c.start + clamp(c.length ? replayMs / c.length : 1, 0, 1) * (c.end - c.start);
}

export function hms(ms: number): string {
  const s = Math.max(0, Math.round(ms / 1000));
  const p = (n: number) => String(n).padStart(2, "0");
  return `${p(Math.floor(s / 3600))}:${p(Math.floor((s % 3600) / 60))}:${p(s % 60)}`;
}

export type Ramp = { t0: number; t1: number; delta: number };
export type Counter = { base: number; ramps: Ramp[] };

export function rampShare(r: Ramp, t: number): number {
  if (r.t1 <= r.t0) return t >= r.t0 ? 1 : 0;
  return clamp((t - r.t0) / (r.t1 - r.t0), 0, 1);
}

export function counterAt(c: Counter, t: number): number {
  return c.ramps.reduce((v, r) => v + r.delta * rampShare(r, t), c.base);
}

export type Lamp = "skipped" | "queued" | "running" | "done" | "failed";
export type Span = { start: number | null; end: number | null; failed?: boolean };

export function lampAt(s: Span | undefined, t: number): Lamp {
  if (!s || s.start === null) return "skipped";
  if (t < s.start) return "queued";
  if (s.end === null || t < s.end) return "running";
  return s.failed ? "failed" : "done";
}

export type TimedEvent = { t: number; event: RunEvent; nodes: NodeId[]; estimated: boolean };

export type Timeline = {
  clock: Clock;
  estimated: string[];
  events: TimedEvent[];
  spans: Record<NodeId, Span>;
  counters: Record<NodeId, Counter>;
  cards: { name: string; span: Span }[];
};

export const STATUS_NODES: Readonly<Record<NodeId, string>> = {
  new: "New", pending: "Pending Review", skip: "Skip", apply: "Apply", watch: "Watch", passed: "Passed",
  applied: "Applied", interview: "Interview", rejected: "Rejected", noreply: "No Reply after applied",
};

const ms = (s: unknown): number | null => {
  if (typeof s !== "string" || !s) return null;
  const t = Date.parse(s);
  return Number.isFinite(t) ? t : null;
};
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | null => (typeof v === "string" ? v : null);
function counts(v: unknown): Record<string, number> | null {
  if (!v || typeof v !== "object" || Array.isArray(v)) return null;
  const out: Record<string, number> = {};
  for (const [k, x] of Object.entries(v)) if (typeof x === "number") out[k] = x;
  return out;
}
const sum = (c: Record<string, number>): number => Object.values(c).reduce((a, b) => a + b, 0);

type Scaffold = {
  start: number;
  end: number;
  estimated: string[];
  events: TimedEvent[];
  scrape: Span | null;
  pack: Span | null;
  score: Span | null;
  cards: { name: string; span: Span; found: number | null; duplicates: number | null; inserted: number | null }[];
  lanes: { span: Span; scored: number | null; accept: number | null; reject: number | null }[];
  packed: number | null;
  moved: { t: number; n: number } | null;
  statusAt: number;
  before: Record<string, number> | null;
  after: Record<string, number> | null;
};

export function buildTimeline(run: Run, events: readonly RunEvent[], lengthMs: number = DEFAULT_REPLAY_MS): Timeline | null {
  const s = events.length ? fromEvents(run, events) : fromRunRecord(run);
  return s ? finish(s, lengthMs) : null;
}

function fromEvents(run: Run, events: readonly RunEvent[]): Scaffold | null {
  const estimated = new Set<string>();
  const start = ms(run.started_at) ?? ms(events[0]?.ts) ?? null;
  if (start === null) return null;
  const timed: TimedEvent[] = [];
  for (const e of events) {
    const t = ms(e.ts);
    const prev = timed[timed.length - 1]?.t ?? start;
    timed.push({ t: t === null ? prev : Math.max(prev, t), event: e, nodes: nodesForEvent(e, run), estimated: t === null });
  }
  const last = timed[timed.length - 1]?.t ?? start;
  const end = Math.max(last, ms(run.finished_at) ?? ms(run.updated_at) ?? last);
  const stepStart = (name: string) => timed.find((x) => x.event.message === `step ${name} started`)?.t ?? null;
  const first = (pred: (e: RunEvent) => boolean) => timed.find((x) => pred(x.event)) ?? null;
  const lastOf = (pred: (e: RunEvent) => boolean) => [...timed].reverse().find((x) => pred(x.event)) ?? null;
  const failed = run.state === "failed" ? run.failed_step : null;
  const endEvent = first((e) => e.step === "end");
  const stop = endEvent?.t ?? end;

  const cardEvents = timed.filter((x) => x.event.step === "scrape" && str(x.event.counts.card) !== null && num(x.event.counts.attempt) !== null);
  const listLine = first((e) => e.step === "scrape" && Array.isArray(e.counts.cards));
  const scrapeStart = stepStart("scraping") ?? listLine?.t ?? null;
  const packStep = stepStart("exporting");
  const packLine = first((e) => e.step === "pack" && num(e.counts.packed) !== null);
  const scoreStep = stepStart("scoring");
  if (scrapeStart !== null && stepStart("scraping") === null && (packStep === null || scoreStep === null)) {
    estimated.add("This run's log has no step start lines: each step starts when the step before it ends.");
  }
  const lastCard = cardEvents[cardEvents.length - 1]?.t ?? null;
  const scrapeEnd = packStep ?? packLine?.t ?? (failed === "scraping" ? stop : lastCard);
  const scrape: Span | null = scrapeStart === null ? null : { start: scrapeStart, end: scrapeEnd, failed: failed === "scraping" };

  const byCard = new Map<string, TimedEvent>();
  for (const x of cardEvents) byCard.set(str(x.event.counts.card) ?? "", x);
  const cards = [...byCard.entries()].map(([name, x]) => {
    const c = x.event.counts;
    let s0 = ms(c.started_at);
    if (s0 === null) {
      const secs = num(c.seconds);
      s0 = secs !== null ? x.t - secs * 1000 : scrapeStart ?? start;
      estimated.add(secs !== null
        ? "Card start times are not in this run's log: each card starts its run time before it ends."
        : "Card start times are not in this run's log: each card starts with the scrape.");
    }
    return { name, span: { start: Math.min(s0, x.t), end: x.t, failed: num(c.rc) !== 0 },
      found: num(c.found), duplicates: num(c.duplicates), inserted: num(c.inserted) };
  });

  const packStart = packStep ?? (scrape ? scrape.end : packLine ? packLine.t : null);
  const pack: Span | null = packStart === null && !packLine ? null
    : { start: packStart ?? packLine?.t ?? null, end: packLine?.t ?? (failed === "exporting" ? stop : scoreStep), failed: failed === "exporting" };

  const scoreStart = scoreStep ?? packLine?.t ?? null;
  const scoreLast = lastOf((e) => e.step === "score" || e.step === "import");
  const score: Span | null = scoreStart === null ? null
    : { start: scoreStart, end: failed === "scoring" ? stop : scoreLast?.t ?? stop, failed: failed === "scoring" };

  const lanes = run.packs.slice(0, 3).map((name) => {
    const ev = timed.find((x) => x.event.step === "score" && x.event.counts.pack === name);
    if (!ev || scoreStart === null) return { span: { start: scoreStart, end: score?.end ?? null, failed: failed === "scoring" }, scored: null, accept: null, reject: null };
    const done = ms(ev.event.counts.done_at);
    if (done === null && ev.event.level !== "error") estimated.add("Pack finish times are not in this run's log: every lane ends when the scorer ends.");
    const d = counts(ev.event.counts.decisions);
    return { span: { start: scoreStart, end: Math.max(scoreStart, done ?? ev.t), failed: ev.event.level === "error" },
      scored: num(ev.event.counts.scored), accept: d ? d.accept ?? 0 : null, reject: d ? d.reject ?? 0 : null };
  });

  const movedLine = first((e) => e.step === "status" && num(e.counts.moved) !== null);
  const statusLine = first((e) => e.step === "status" && counts(e.counts.after) !== null);
  const startLine = first((e) => e.step === "start");
  return {
    start, end, estimated: [...estimated], events: timed, scrape, pack, score, cards, lanes,
    packed: packLine ? num(packLine.event.counts.packed) : null,
    moved: movedLine ? { t: movedLine.t, n: num(movedLine.event.counts.moved) ?? 0 } : null,
    statusAt: statusLine?.t ?? stop,
    before: counts(run.status_before) ?? (startLine ? counts(startLine.event.counts.status_before) : null),
    after: counts(run.status_after) ?? (statusLine ? counts(statusLine.event.counts.after) : null),
  };
}

let synthId = -1;
const synth = (t: number, step: string, message: string, nodes: NodeId[], level: RunEvent["level"] = "info"): TimedEvent =>
  ({ t, event: { id: synthId--, ts: new Date(t).toISOString(), step, level, message, counts: {} }, nodes, estimated: true });

function fromRunRecord(run: Run): Scaffold | null {
  const start = ms(run.started_at);
  const end = ms(run.finished_at) ?? ms(run.updated_at);
  if (start === null || end === null || end < start) return null;
  const estimated = ["This run is older than run_events: the times are estimated from its start, end and step run times."];
  const failed = run.state === "failed" ? run.failed_step : null;
  const scoreSecs = num(run.scoring?.seconds);
  const parallel = Math.max(1, num(run.options.parallel) ?? 3);
  const slots = Array.from({ length: parallel }, () => start);
  const names = Object.keys(run.streams);
  const cardsRaw = names.map((name) => {
    const st = run.streams[name];
    const secs = num(st?.seconds);
    const i = slots.indexOf(Math.min(...slots));
    const s0 = slots[i] ?? start;
    const e0 = secs !== null ? Math.min(end, s0 + secs * 1000) : null;
    if (e0 !== null) slots[i] = e0;
    return { name, s0, e0, st };
  });
  const scoreStart = scoreSecs !== null ? Math.max(start, end - scoreSecs * 1000) : null;
  const known = cardsRaw.map((c) => c.e0).filter((x): x is number => x !== null);
  const scrapeEnd = names.length ? (known.length ? Math.max(...known) : scoreStart ?? (start + end) / 2) : null;
  const sStart = scoreStart ?? (scrapeEnd !== null ? (scrapeEnd + end) / 2 : start);
  const cards = cardsRaw.map((c) => ({ name: c.name, span: { start: c.s0, end: c.e0 ?? scrapeEnd ?? end, failed: c.st?.state === "failed" },
    found: num(c.st?.found), duplicates: num(c.st?.duplicates), inserted: num(c.st?.new_jobs) }));
  const scrape: Span | null = names.length ? { start, end: scrapeEnd, failed: failed === "scraping" } : null;
  const pack: Span = { start: scrapeEnd ?? start, end: Math.max(scrapeEnd ?? start, sStart), failed: failed === "exporting" };
  const score: Span = { start: sStart, end, failed: failed === "scoring" };
  const events: TimedEvent[] = [synth(start, "start", `run ${run.run_id} started (from the run record)`, ["cards"])];
  for (const c of cards) {
    events.push(synth(c.span.end ?? end, "scrape", `${c.name}: found ${c.found ?? "?"}, inserted ${c.inserted ?? "?"}, duplicates ${c.duplicates ?? "?"} (from the run record)`,
      (c.duplicates ?? 0) > 0 ? ["scrape", "dedupe", "register"] : ["scrape", "register"]));
  }
  if (run.packed_jobs !== null) events.push(synth(pack.end ?? sStart, "pack", `packed ${run.packed_jobs} job(s) in ${run.packs.length} pack(s) (from the run record)`, ["new", "pack"]));
  events.push(synth(end, "end", `run ${run.state}${run.error ? `: ${run.error}` : ""}`, ["register"], run.state === "failed" ? "error" : "info"));
  events.sort((a, b) => a.t - b.t);
  return {
    start, end, estimated, events, scrape, pack, score, cards,
    lanes: run.packs.slice(0, 3).map(() => ({ span: score, scored: null, accept: null, reject: null })),
    packed: run.packed_jobs ?? null, moved: null, statusAt: end,
    before: counts(run.status_before), after: counts(run.status_after),
  };
}

function finish(s: Scaffold, lengthMs: number): Timeline {
  const spans: Record<NodeId, Span> = {};
  const counters: Record<NodeId, Counter> = {};
  if (s.scrape) {
    spans.cards = s.scrape; spans.scrape = s.scrape; spans.dedupe = s.scrape;
    const ramps = (k: "found" | "duplicates" | "inserted"): Ramp[] =>
      s.cards.flatMap((c) => { const v = c[k]; return v === null || c.span.start === null ? [] : [{ t0: c.span.start, t1: c.span.end ?? c.span.start, delta: v }]; });
    if (s.cards.some((c) => c.found !== null)) counters.scrape = { base: 0, ramps: ramps("found") };
    if (s.cards.some((c) => c.duplicates !== null)) counters.dedupe = { base: 0, ramps: ramps("duplicates") };
  }
  if (s.pack) {
    spans.pack = s.pack; spans.new = s.pack;
    if (s.packed !== null && s.pack.start !== null) counters.pack = { base: 0, ramps: [{ t0: s.pack.start, t1: s.pack.end ?? s.pack.start, delta: s.packed }] };
  }
  s.lanes.forEach((l, i) => {
    spans[`lane${i + 1}`] = l.span;
    if (l.scored !== null && l.span.start !== null) counters[`lane${i + 1}`] = { base: 0, ramps: [{ t0: l.span.start, t1: l.span.end ?? l.span.start, delta: l.scored }] };
  });

  if (s.before) {
    const before = s.before;
    const inserted: Ramp[] = s.cards.flatMap((c) => (c.inserted === null || c.span.start === null ? [] : [{ t0: c.span.start, t1: c.span.end ?? c.span.start, delta: c.inserted }]));
    const laneRamps = (k: "accept" | "reject", sign: number): Ramp[] =>
      s.lanes.flatMap((l) => { const v = l[k]; return v === null || l.span.start === null ? [] : [{ t0: l.span.start, t1: l.span.end ?? l.span.start, delta: sign * v }]; });
    const moves: Record<NodeId, Ramp[]> = {
      new: [...inserted, ...laneRamps("accept", -1), ...laneRamps("reject", -1)],
      pending: laneRamps("accept", 1),
      skip: laneRamps("reject", 1),
      applied: s.moved ? [{ t0: s.moved.t, t1: s.moved.t, delta: -s.moved.n }] : [],
      noreply: s.moved ? [{ t0: s.moved.t, t1: s.moved.t, delta: s.moved.n }] : [],
    };
    for (const [id, status] of Object.entries(STATUS_NODES)) {
      const c: Counter = { base: before[status] ?? 0, ramps: [...(moves[id] ?? [])] };
      if (s.after) {
        const gap = (s.after[status] ?? 0) - counterAt(c, Infinity);
        if (gap) c.ramps.push({ t0: s.statusAt, t1: s.statusAt, delta: gap });
      }
      counters[id] = c;
    }
    const reg: Counter = { base: sum(before), ramps: inserted };
    if (s.after) {
      const gap = sum(s.after) - counterAt(reg, Infinity);
      if (gap) reg.ramps.push({ t0: s.statusAt, t1: s.statusAt, delta: gap });
    }
    counters.register = reg;
  } else if (s.cards.length || s.lanes.length) {
    s.estimated.push("This run has no status counts from before it started: the status nodes keep today's counts.");
  }
  return {
    clock: makeClock(s.start, s.end, lengthMs), estimated: s.estimated, events: s.events, spans, counters,
    cards: s.cards.map((c) => ({ name: c.name, span: c.span })),
  };
}

export type Frame = {
  replayMs: number;
  real: number;
  cursor: number;
  lamps: Record<NodeId, Lamp>;
  values: Record<NodeId, number>;
  heat: Record<NodeId, number>;
  cardsRunning: number;
  cardsDone: number;
};

export const HEAT_HALF_LIFE_MS = 700;

export function frameAt(tl: Timeline, replayMs: number): Frame {
  const a = clamp(replayMs, 0, tl.clock.length);
  const real = toReal(tl.clock, a);
  const lamps: Record<NodeId, Lamp> = {};
  for (const [id, sp] of Object.entries(tl.spans)) lamps[id] = lampAt(sp, real);
  const values: Record<NodeId, number> = {};
  for (const [id, c] of Object.entries(tl.counters)) values[id] = Math.round(counterAt(c, real));
  const lastHit = new Map<NodeId, number>();
  let cursor = -1;
  tl.events.forEach((x, i) => {
    const at = toReplay(tl.clock, x.t);
    if (at > a) return;
    cursor = i;
    for (const n of x.nodes) lastHit.set(n, at);
  });
  const heat: Record<NodeId, number> = {};
  for (const [id, at] of lastHit) heat[id] = Math.pow(0.5, (a - at) / HEAT_HALF_LIFE_MS);
  const cardLamps = tl.cards.map((c) => lampAt(c.span, real));
  return {
    replayMs: a, real, cursor, lamps, values, heat,
    cardsRunning: cardLamps.filter((l) => l === "running").length,
    cardsDone: cardLamps.filter((l) => l === "done" || l === "failed").length,
  };
}

export function stepPositions(tl: Timeline): number[] {
  return [...new Set(tl.events.map((x) => Math.ceil(toReplay(tl.clock, x.t))))].sort((a, b) => a - b);
}

export const nextStep = (steps: readonly number[], at: number): number => steps.find((s) => s > at + 0.5) ?? steps[steps.length - 1] ?? at;
export const prevStep = (steps: readonly number[], at: number): number => [...steps].reverse().find((s) => s < at - 0.5) ?? 0;
