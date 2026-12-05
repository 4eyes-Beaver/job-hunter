import type { JevCall } from "@/api/types";
import { isTier, matchTier, TIERS, type Tier } from "./tier";
import type { Tone } from "./tone";

export const NEAR = 0.07;

export const OUTCOMES = ["accept", "borderline", "reject", "unknown"] as const;
export type Outcome = (typeof OUTCOMES)[number];

export const OUTCOME_LOOK: Record<Outcome, { label: string; glyph: string; tone: Extract<Tone, "ok" | "warn" | "neutral" | "quiet"> }> = {
  accept: { label: "Accept", glyph: "✓", tone: "ok" },
  borderline: { label: "Borderline", glyph: "≈", tone: "warn" },
  reject: { label: "Reject", glyph: "✕", tone: "neutral" },
  unknown: { label: "Unknown", glyph: "·", tone: "quiet" },
};

type Decided = Pick<JevCall, "decision" | "deciding_p" | "deciding_question" | "error_category">;

export function outcomeOf(c: Decided, threshold: number): Outcome {
  if (c.error_category || c.decision === null || c.decision === "unknown") return "unknown";
  const onAnswer = c.deciding_p !== null && c.deciding_question !== null && c.deciding_question !== "family";
  if (onAnswer && Math.abs((c.deciding_p ?? 0) - threshold) <= NEAR) return "borderline";
  return c.decision;
}

export function isOutcome(v: unknown): v is Outcome {
  return OUTCOMES.some((o) => o === v);
}


export const HISTORY_SORTS = ["time", "p", "anzsco", "fit", "tier", "latency"] as const;
export type HistorySort = (typeof HISTORY_SORTS)[number];
export type HistoryKind = "ad" | "canary";
export type HistoryOrder = "asc" | "desc";
export const DEFAULT_ORDER: Record<HistorySort, HistoryOrder> = {
  time: "asc", p: "desc", anzsco: "desc", fit: "desc", tier: "asc", latency: "desc",
};
export const HISTORY_PAGE_SIZE = 100;
export type ErrorFilter = "any" | "none";

export type HistorySearch = {
  run: string | null;
  kind: HistoryKind;
  outcome: Outcome | null;
  tier: Tier | null;
  error: ErrorFilter | null;
  sort: HistorySort;
  order: HistoryOrder;
  page: number;
  rejects: boolean;
  tab: HistoryTab;
};

export const HISTORY_TABS = ["calls", "flow"] as const;
export type HistoryTab = (typeof HISTORY_TABS)[number];

export const DECIDE_OUTCOMES: readonly Outcome[] = ["accept", "borderline"];
export const DEFAULT_SORT: HistorySort = "fit";

export const hidesRejects = (s: HistorySearch): boolean => !s.rejects && !s.outcome && !s.error && s.kind === "ad";

const text = (v: unknown): string => (typeof v === "string" ? v : typeof v === "number" ? String(v) : "");

export function parseHistorySearch(raw: Record<string, unknown>): HistorySearch {
  const run = text(raw.run);
  const sort = HISTORY_SORTS.find((x) => x === raw.sort) ?? DEFAULT_SORT;
  return {
    run: /^\d{8}_\d{6}_[0-9a-f]{4}$/.test(run) ? run : null,
    kind: raw.kind === "canary" ? "canary" : "ad",
    outcome: isOutcome(raw.outcome) ? raw.outcome : null,
    tier: isTier(raw.tier) ? raw.tier : null,
    error: raw.error === "any" || raw.error === "none" ? raw.error : null,
    sort,
    order: raw.order === "asc" || raw.order === "desc" ? raw.order : DEFAULT_ORDER[sort],
    page: Math.max(1, Math.floor(Number(text(raw.page)) || 1)),
    rejects: raw.rejects === "1" || raw.rejects === 1 || raw.rejects === true,
    tab: raw.tab === "flow" ? "flow" : "calls",
  };
}

export function compactHistorySearch(s: HistorySearch): Record<string, string> {
  const out: Record<string, string> = {};
  if (s.run) out.run = s.run;
  if (s.kind !== "ad") out.kind = s.kind;
  if (s.outcome) out.outcome = s.outcome;
  if (s.tier) out.tier = s.tier;
  if (s.error) out.error = s.error;
  if (s.sort !== DEFAULT_SORT) out.sort = s.sort;
  if (s.order !== DEFAULT_ORDER[s.sort]) out.order = s.order;
  if (s.page > 1) out.page = String(s.page);
  if (s.rejects) out.rejects = "1";
  if (s.tab !== "calls") out.tab = s.tab;
  return out;
}

export function historyLinkFor(check: string, runId: string): Record<string, string> | null {
  const all = { run: runId, rejects: "1" };
  switch (check) {
    case "jev_errors": return { run: runId, error: "any" };
    case "latency_p95": return { ...all, sort: "latency" };
    case "review_near_threshold": return { run: runId, outcome: "borderline" };
    case "canary": return { run: runId, kind: "canary" };
    case "drift_unknown": return { run: runId, outcome: "unknown" };
    case "drift_accept_rate": return { run: runId, outcome: "accept" };
    case "drift_fit": return all;
    case "tokens_per_job": return { ...all, sort: "latency" };
    default: return null;
  }
}


export type BatchRow = { call: JevCall; outcome: Outcome; tier: Tier };

export function batchRows(calls: readonly JevCall[], s: HistorySearch, threshold: number): BatchRow[] {
  const rows = calls
    .filter((c) => (s.kind === "canary" ? c.call_kind === "canary" : c.call_kind === "ad") && c.question_set === "ad")
    .map((call) => ({ call, outcome: outcomeOf(call, threshold), tier: matchTier(call.anzsco_score, call.fit_score) }))
    .filter((r) => !s.outcome || r.outcome === s.outcome)
    .filter((r) => !hidesRejects(s) || DECIDE_OUTCOMES.includes(r.outcome))
    .filter((r) => !s.tier || r.tier === s.tier)
    .filter((r) => !s.error || (s.error === "any" ? Boolean(r.call.error_category) : !r.call.error_category));
  return sortRows(rows, s.sort, s.order);
}

function keysOf(sort: HistorySort, r: BatchRow): (number | null)[] {
  const c = r.call;
  switch (sort) {
    case "time": return [Date.parse(c.created_at), c.id];
    case "p": return [c.deciding_p];
    case "anzsco": return [c.anzsco_score];
    case "fit": return [c.fit_score, c.anzsco_score];
    case "latency": return [c.latency_ms];
    case "tier": return [TIERS.indexOf(r.tier), -((c.anzsco_score ?? 0) + (c.fit_score ?? 0))];
  }
}

export function sortRows(rows: readonly BatchRow[], sort: HistorySort, order: HistoryOrder): BatchRow[] {
  const sign = order === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const [ka, kb] = [keysOf(sort, a), keysOf(sort, b)];
    for (let i = 0; i < ka.length; i++) {
      const [x, y] = [ka[i] ?? null, kb[i] ?? null];
      if (x === y) continue;
      if (x === null) return 1;
      if (y === null) return -1;
      return sign * (x - y);
    }
    return a.call.id - b.call.id;
  });
}

export function toggleSort(s: HistorySearch, sort: HistorySort): HistorySearch {
  const order = s.sort === sort ? (s.order === "asc" ? "desc" : "asc") : DEFAULT_ORDER[sort];
  return { ...s, sort, order, page: 1 };
}

const SCOPE_KEYS = ["run", "kind", "outcome", "tier", "error", "sort", "order", "rejects"] as const satisfies readonly (keyof HistorySearch)[];

export function withPage(prev: HistorySearch, next: HistorySearch): HistorySearch {
  return SCOPE_KEYS.every((k) => prev[k] === next[k]) ? next : { ...next, page: 1 };
}

export type PageOf<T> = { rows: T[]; page: number; pages: number; from: number; to: number; total: number };

export function pageOf<T>(rows: readonly T[], page: number, size = HISTORY_PAGE_SIZE): PageOf<T> {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const p = Math.min(Math.max(1, page), pages);
  const start = (p - 1) * size;
  const slice = rows.slice(start, start + size);
  return { rows: slice, page: p, pages, from: slice.length ? start + 1 : 0, to: start + slice.length, total: rows.length };
}

export function emptyColumns(rows: readonly BatchRow[]): Set<"error" | "flags" | "latency" | "p"> {
  const out = new Set<"error" | "flags" | "latency" | "p">();
  if (!rows.some((r) => r.call.error_category)) out.add("error");
  if (!rows.some((r) => (r.call.flags ?? []).length > 0 || r.call.desc_truncated || r.call.attempt > 1)) out.add("flags");
  if (!rows.some((r) => r.call.latency_ms !== null)) out.add("latency");
  if (!rows.some((r) => r.call.deciding_p !== null)) out.add("p");
  return out;
}

export type BatchSummary = {
  rows: number;
  outcomes: Record<Outcome, number>;
  tiers: Record<Tier, number>;
  errors: number;
  p50: number | null;
  p95: number | null;
};

export function percentile(values: readonly number[], q: number): number | null {
  if (values.length === 0) return null;
  const s = [...values].sort((a, b) => a - b);
  return s[Math.min(s.length - 1, Math.max(0, Math.ceil(q * s.length) - 1))] ?? null;
}

export function summarise(rows: readonly BatchRow[]): BatchSummary {
  const outcomes: Record<Outcome, number> = { accept: 0, borderline: 0, reject: 0, unknown: 0 };
  const tiers: Record<Tier, number> = { top: 0, highlight: 0, review: 0, below: 0 };
  const lat: number[] = [];
  let errors = 0;
  for (const r of rows) {
    outcomes[r.outcome] += 1;
    if (r.call.error_category) errors += 1;
    else {
      tiers[r.tier] += 1;
      if (r.call.latency_ms !== null) lat.push(r.call.latency_ms);
    }
  }
  return { rows: rows.length, outcomes, tiers, errors, p50: percentile(lat, 0.5), p95: percentile(lat, 0.95) };
}


export type InputCard = { id: string; title: string; value: string; note: string | null; warn: boolean };

export function inputCards(c: JevCall, mayBeCut: boolean): InputCard[] {
  const chars = c.desc_chars;
  const cut = c.desc_truncated === true || mayBeCut;
  return [
    { id: "role", title: "role", value: c.title || "–", note: c.company || null, warn: false },
    { id: "source", title: "source", value: c.source || "–", note: c.category || null, warn: false },
    {
      id: "description", title: "description", value: chars === null ? "–" : `${chars.toLocaleString("en-AU")} chars`,
      note: c.desc_truncated === true ? "shorter than the stored ad" : mayBeCut ? "may be cut: many ads end at this length" : null,
      warn: cut,
    },
    {
      id: "fs", title: "fs roster", value: c.fs_roster === null ? "–" : c.fs_roster ? "on the banks roster" : "not on the roster",
      note: null, warn: false,
    },
  ];
}

export type OutcomeRow =
  | { kind: "decision"; outcome: Outcome; p: number | null; winner: boolean }
  | { kind: "score"; id: "anzsco" | "fit"; label: string; value: number | null }
  | { kind: "tier"; tier: Tier };

export function outcomeRows(c: JevCall, threshold: number): OutcomeRow[] {
  const won = outcomeOf(c, threshold);
  return [
    ...OUTCOMES.map((o): OutcomeRow => ({ kind: "decision", outcome: o, winner: o === won, p: o === won ? c.deciding_p : null })),
    { kind: "score", id: "anzsco", label: "ANZSCO 224712", value: c.anzsco_score },
    { kind: "score", id: "fit", label: "fit to candidate", value: c.fit_score },
    { kind: "tier", tier: matchTier(c.anzsco_score, c.fit_score) },
  ];
}

export function wire(x1: number, y1: number, x2: number, y2: number): string {
  const mx = (x1 + x2) / 2;
  return `M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`;
}

export function rowCentres(n: number, top: number, height: number): number[] {
  const step = height / n;
  return Array.from({ length: n }, (_, i) => top + step * (i + 0.5));
}


export type TimelinePoint = { id: number; run: string; at: string; kind: JevCall["call_kind"]; outcome: Outcome;
  p: number | null; anzsco: number | null; fit: number | null; shift: number | null };

export function timeline(calls: readonly JevCall[], threshold: number): TimelinePoint[] {
  const ad = calls.filter((c) => c.question_set === "ad" && !c.error_category)
    .sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id - b.id);
  return ad.map((c, i) => {
    const prev = ad[i - 1];
    const shift = prev && prev.anzsco_score !== null && c.anzsco_score !== null ? c.anzsco_score - prev.anzsco_score : null;
    return { id: c.id, run: c.run_id, at: c.created_at, kind: c.call_kind, outcome: outcomeOf(c, threshold),
      p: c.deciding_p, anzsco: c.anzsco_score, fit: c.fit_score, shift };
  });
}


export const STEP_MS = 2400;

export type Replay =
  | { mode: "idle" }
  | { mode: "playing"; index: number }
  | { mode: "paused"; index: number };

export type ReplayEvent =
  | { type: "play" }
  | { type: "pause" }
  | { type: "stop" }
  | { type: "tick" }
  | { type: "step"; by: 1 | -1 }
  | { type: "resize" };

export const REPLAY_IDLE: Replay = { mode: "idle" };

export function replay(s: Replay, e: ReplayEvent, size: number): Replay {
  if (size <= 0) return REPLAY_IDLE;
  const last = size - 1;
  switch (e.type) {
    case "play":
      if (s.mode === "playing") return s;
      if (s.mode === "paused" && s.index < last) return { mode: "playing", index: s.index };
      return { mode: "playing", index: 0 };
    case "pause":
      return s.mode === "playing" ? { mode: "paused", index: s.index } : s;
    case "stop":
      return REPLAY_IDLE;
    case "tick":
      if (s.mode !== "playing") return s;
      return s.index >= last ? { mode: "paused", index: last } : { mode: "playing", index: s.index + 1 };
    case "step": {
      if (s.mode === "idle") return { mode: "paused", index: e.by === 1 ? 0 : last };
      return { mode: "paused", index: Math.min(last, Math.max(0, s.index + e.by)) };
    }
    case "resize":
      return s.mode === "idle" ? s : { ...s, index: Math.min(s.index, last) };
  }
}
