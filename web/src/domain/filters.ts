import { parseJobId, type JobId } from "@/api/keys";
import type { JobFlag, JobsQuery, SortKey, Status } from "@/api/types";
import { flagLabel } from "./health";
import { STATUSES } from "./status";
import { isTier, TIER_LOOK, type Tier } from "./tier";

export const VIEWS = [
  { id: "queue", label: "Work queue", statuses: ["New", "Pending Review"] },
  { id: "shortlist", label: "Shortlist", statuses: ["Apply", "Watch"] },
  { id: "live", label: "Live", statuses: ["Applied", "Interview"] },
  { id: "passed", label: "Passed", statuses: ["Passed"] },
  { id: "rejected", label: "Rejected", statuses: ["Rejected"] },
  { id: "all", label: "All", statuses: [] },
] as const satisfies ReadonlyArray<{ id: string; label: string; statuses: readonly Status[] }>;

export type ViewId = (typeof VIEWS)[number]["id"];
export type FlagKind = JobFlag["flag"];
export const FLAG_KINDS: readonly FlagKind[] = ["near_threshold", "fs_disagree", "contradiction"];
const isFlag = (v: unknown): v is FlagKind => FLAG_KINDS.some((f) => f === v);
export type Fs = "yes" | "no" | "unknown";
export type Order = "asc" | "desc";

export type RegisterSearch = {
  view: ViewId;
  status: Status[];
  board: string[];
  lane: string[];
  category: string[];
  decision: string[];
  q: string;
  fs: Fs | null;
  minAnzsco: number | null;
  tier: Tier | null;
  flag: FlagKind | null;
  sort: SortKey;
  order: Order;
  page: number;
  size: number;
  job: JobId | null;
};

export const PAGE_SIZES = [25, 50, 100, 200] as const;

const SORT_KEYS: readonly SortKey[] = [
  "first_seen_at", "last_seen_at", "title", "company", "status", "cluster",
  "anzsco_score", "fit_score", "jev_decision", "lane", "search_mode", "applied_at", "tier",
];

const text = (v: unknown): string => (typeof v === "string" ? v : typeof v === "number" && Number.isFinite(v) ? String(v) : "");
const strings = (v: unknown): string[] =>
  Array.isArray(v) ? v.map(text).filter(Boolean) : text(v).split(",").filter(Boolean);
const num = (v: unknown): number | null => {
  const n = typeof v === "number" ? v : typeof v === "string" && v.trim() ? Number(v) : NaN;
  return Number.isFinite(n) ? n : null;
};

export function parseRegisterSearch(raw: Record<string, unknown>): RegisterSearch {
  const view = VIEWS.find((v) => v.id === raw.view)?.id ?? "queue";
  const sort = SORT_KEYS.find((k) => k === raw.sort) ?? "anzsco_score";
  const size = PAGE_SIZES.find((s) => s === num(raw.size)) ?? 50;
  const fs = raw.fs === "yes" || raw.fs === "no" || raw.fs === "unknown" ? raw.fs : null;
  return {
    view,
    status: strings(raw.status).filter(isStatus),
    board: strings(raw.board),
    lane: strings(raw.lane),
    category: strings(raw.category),
    decision: strings(raw.decision),
    q: text(raw.q),
    fs,
    minAnzsco: num(raw.minAnzsco),
    tier: isTier(raw.tier) ? raw.tier : null,
    flag: isFlag(raw.flag) ? raw.flag : null,
    sort,
    order: raw.order === "asc" ? "asc" : "desc",
    page: Math.max(0, Math.floor(num(raw.page) ?? 0)),
    size,
    job: parseJobId(raw.job),
  };
}

export function compactSearch(s: RegisterSearch): Partial<Record<keyof RegisterSearch, unknown>> {
  const out: Partial<Record<keyof RegisterSearch, unknown>> = {};
  if (s.view !== "queue") out.view = s.view;
  if (s.status.length) out.status = s.status.join(",");
  if (s.board.length) out.board = s.board.join(",");
  if (s.lane.length) out.lane = s.lane.join(",");
  if (s.category.length) out.category = s.category.join(",");
  if (s.decision.length) out.decision = s.decision.join(",");
  if (s.q) out.q = s.q;
  if (s.fs) out.fs = s.fs;
  if (s.minAnzsco !== null) out.minAnzsco = s.minAnzsco;
  if (s.tier) out.tier = s.tier;
  if (s.flag) out.flag = s.flag;
  if (s.sort !== "anzsco_score") out.sort = s.sort;
  if (s.order !== "desc") out.order = s.order;
  if (s.page) out.page = s.page;
  if (s.size !== 50) out.size = s.size;
  if (s.job) out.job = s.job;
  return out;
}

export function viewStatuses(view: ViewId): Status[] {
  return [...(VIEWS.find((v) => v.id === view)?.statuses ?? [])];
}

export function toQuery(s: RegisterSearch): JobsQuery {
  return {
    status: s.status.length ? [...s.status] : viewStatuses(s.view),
    board: s.board,
    lane: s.lane,
    category: s.category,
    decision: s.decision,
    q: s.q || null,
    fs: s.fs,
    min_anzsco: s.minAnzsco,
    tier: s.tier ? [s.tier] : [],
    flag: s.flag ? [s.flag] : [],
    sort: s.sort,
    order: s.order,
    limit: s.size,
    offset: s.page * s.size,
  };
}

export type Chip = { id: string; label: string; without: RegisterSearch };

export function chipsOf(s: RegisterSearch): Chip[] {
  const base = { ...s, page: 0 };
  const list = (field: "board" | "lane" | "category" | "decision", name: string): Chip[] =>
    s[field].map((v) => ({
      id: `${field}:${v}`,
      label: `${name}: ${v}`,
      without: { ...base, [field]: s[field].filter((x) => x !== v) },
    }));
  const chips = [
    ...s.status.map((v) => ({ id: `status:${v}`, label: `Status: ${v}`, without: { ...base, status: s.status.filter((x) => x !== v) } })),
    ...list("board", "Board"),
    ...list("category", "Category"),
    ...list("lane", "Lane"),
    ...list("decision", "JEV"),
  ];
  if (s.q) chips.push({ id: "q", label: `Search: “${s.q}”`, without: { ...base, q: "" } });
  if (s.fs) chips.push({ id: "fs", label: `Financial services: ${s.fs}`, without: { ...base, fs: null } });
  if (s.minAnzsco !== null)
    chips.push({ id: "anz", label: `ANZSCO ≥ ${s.minAnzsco}/100`, without: { ...base, minAnzsco: null } });
  if (s.tier) chips.push({ id: "tier", label: `Tier: ${TIER_LOOK[s.tier].label}`, without: { ...base, tier: null } });
  if (s.flag) chips.push({ id: "flag", label: `Check scoring: ${flagLabel(s.flag)}`, without: { ...base, flag: null } });
  return chips;
}

export function isStatus(v: unknown): v is Status {
  return STATUSES.some((s) => s === v);
}
