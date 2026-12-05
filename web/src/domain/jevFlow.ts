import type { JevCall, CallKind } from "@/api/types";
import { outcomeOf, type Outcome } from "./history";

export const FLOW_RESULTS = ["accept", "borderline", "reject", "unknown"] as const;
export type FlowResult = (typeof FLOW_RESULTS)[number];
export const FLOW_LOOK: Record<FlowResult, { label: string; cssVar: string }> = {
  accept: { label: "Accept", cssVar: "--ok" },
  borderline: { label: "Borderline", cssVar: "--amber" },
  reject: { label: "Rejected", cssVar: "--fail" },
  unknown: { label: "Unknown", cssVar: "--dim" },
};
export const toResult = (o: Outcome): FlowResult => o;

export const TRAVEL_SHARE = 0.3;
export const HUB_IN = 0.45;
export const HUB_OUT = 0.55;

export type Particle = {
  call: JevCall;
  board: number;
  result: FlowResult;
  launch: number;
  arrive: number;
  lane: number;
};

export type Counts = Record<FlowResult, number>;
export const zeroCounts = (): Counts => ({ accept: 0, borderline: 0, reject: 0, unknown: 0 });

export type FlowBatch = {
  boards: { key: string; calls: number }[];
  particles: Particle[];
  totals: Counts;
  arrivals: Record<FlowResult, number[]>;
};

export function flowCalls(calls: readonly JevCall[], kind: Extract<CallKind, "ad" | "canary">): JevCall[] {
  return calls
    .filter((c) => c.call_kind === kind && c.question_set === "ad")
    .sort((a, b) => Date.parse(a.created_at) - Date.parse(b.created_at) || a.id - b.id);
}

const spread = (id: number): number => (((id * 2654435761) >>> 0) % 1000) / 500 - 1;

export function buildFlow(calls: readonly JevCall[], threshold: number): FlowBatch {
  const byBoard = new Map<string, number>();
  for (const c of calls) byBoard.set(c.source || "(none)", (byBoard.get(c.source || "(none)") ?? 0) + 1);
  const boards = [...byBoard.entries()].map(([key, n]) => ({ key, calls: n })).sort((a, b) => b.calls - a.calls || a.key.localeCompare(b.key));
  const index = new Map(boards.map((b, i) => [b.key, i]));
  const n = calls.length;
  const room = 1 - TRAVEL_SHARE;
  const totals = zeroCounts();
  const arrivals: Record<FlowResult, number[]> = { accept: [], borderline: [], reject: [], unknown: [] };
  const particles = calls.map((call, i): Particle => {
    const result = toResult(outcomeOf(call, threshold));
    const launch = n > 1 ? (i / (n - 1)) * room : 0;
    const arrive = launch + TRAVEL_SHARE;
    totals[result] += 1;
    arrivals[result].push(arrive);
    return { call, board: index.get(call.source || "(none)") ?? 0, result, launch, arrive, lane: spread(call.id) };
  });
  return { boards, particles, totals, arrivals };
}

function upTo(sorted: readonly number[], x: number): number {
  let lo = 0;
  let hi = sorted.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if ((sorted[mid] ?? 0) <= x) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

export function countsAt(f: FlowBatch, share: number): Counts {
  const s = share >= 1 ? Infinity : share;
  const out = zeroCounts();
  for (const r of FLOW_RESULTS) out[r] = upTo(f.arrivals[r], s + 1e-9);
  return out;
}

export function arrivedCount(f: FlowBatch, share: number): number {
  const s = share >= 1 ? Infinity : share + 1e-9;
  let lo = 0;
  let hi = f.particles.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if ((f.particles[mid]?.arrive ?? 0) <= s) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

export type Leg = { leg: "wait" | "in" | "hub" | "out" | "done"; t: number };

const ease = (x: number): number => (x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2);

export function legAt(p: Particle, share: number): Leg {
  if (share < p.launch) return { leg: "wait", t: 0 };
  if (share >= p.arrive) return { leg: "done", t: 1 };
  const x = (share - p.launch) / (p.arrive - p.launch);
  if (x < HUB_IN) return { leg: "in", t: ease(x / HUB_IN) };
  if (x < HUB_OUT) return { leg: "hub", t: (x - HUB_IN) / (HUB_OUT - HUB_IN) };
  return { leg: "out", t: ease((x - HUB_OUT) / (1 - HUB_OUT)) };
}

export function inFlight(f: FlowBatch, share: number): Particle[] {
  const out: Particle[] = [];
  for (const p of f.particles) {
    if (p.launch > share) break;
    if (share < p.arrive) out.push(p);
  }
  return out;
}

export type Pt = { x: number; y: number };
export function bezier(a: Pt, b: Pt, t: number): Pt {
  const mx = (a.x + b.x) / 2;
  const u = 1 - t;
  const x = u * u * u * a.x + 3 * u * u * t * mx + 3 * u * t * t * mx + t * t * t * b.x;
  const y = u * u * u * a.y + 3 * u * u * t * a.y + 3 * u * t * t * b.y + t * t * t * b.y;
  return { x, y };
}


export type Breakdown = { key: string } & Counts & { total: number };

export function breakdown(particles: readonly Particle[], keyOf: (p: Particle) => string): Breakdown[] {
  const m = new Map<string, Breakdown>();
  for (const p of particles) {
    const k = keyOf(p);
    const row = m.get(k) ?? { key: k, ...zeroCounts(), total: 0 };
    row[p.result] += 1;
    row.total += 1;
    m.set(k, row);
  }
  return [...m.values()].sort((a, b) => b.total - a.total || a.key.localeCompare(b.key));
}

export function scoreBins(particles: readonly Particle[], score: "fit_score" | "anzsco_score"): { bins: Breakdown[]; missing: number } {
  const bins: Breakdown[] = Array.from({ length: 10 }, (_, i) => ({ key: i === 9 ? "90–100" : `${i * 10}–${i * 10 + 9}`, ...zeroCounts(), total: 0 }));
  let missing = 0;
  for (const p of particles) {
    const v = p.call[score];
    if (v === null || !Number.isFinite(v)) { missing += 1; continue; }
    const bin = bins[Math.min(9, Math.max(0, Math.floor(v / 10)))];
    if (!bin) continue;
    bin[p.result] += 1;
    bin.total += 1;
  }
  return { bins, missing };
}

export const BOARD_NAMES: Readonly<Record<string, string>> = {
  linkedin: "LinkedIn", seek: "Seek", indeed: "Indeed", efinancialcareers: "EFCareer", glassdoor: "Glassdoor", banks: "Banks",
};
export const boardName = (key: string): string => BOARD_NAMES[key] ?? key;
