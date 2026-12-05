import type { PackPreview, Run, RunStartBody } from "@/api/types";

export const SCORABLE = ["New", "Apply", "Watch"] as const;
export const SCORE_ONLY_DEFAULT: readonly string[] = ["New"];

export function scoreOnlyBody(statuses: readonly string[], maxJobs: number): RunStartBody {
  const picked = SCORABLE.filter((s) => statuses.includes(s));
  return { mode: "auto-score", statuses: picked, max_jobs: Math.max(0, Math.floor(maxJobs) || 0), limit: 50, parallel: 3, max_queries: 0 };
}

export function isScoreOnly(run: Pick<Run, "options">): boolean {
  const cats = run.options.categories;
  return Array.isArray(cats) && cats.length === 0;
}

export function runStatuses(run: Pick<Run, "options">): string[] {
  const s = run.options.statuses;
  return Array.isArray(s) && s.length ? s.map(String) : [...SCORABLE];
}

export function previewText(p: PackPreview): string {
  const what = `${p.with_status} ${p.statuses.join("/")} job${p.with_status === 1 ? "" : "s"}`;
  if (p.to_pack === 0)
    return p.with_status === 0 ? `Nothing to score: no ${p.statuses.join("/")} jobs.` : `Nothing to score: all ${what} are in a pack still waiting to be scored.`;
  const parts = [`Will pack ${p.to_pack} of ${what}`];
  if (p.max_jobs && p.to_pack === p.max_jobs && p.with_status - p.in_waiting_packs > p.max_jobs) parts.push(`capped at ${p.max_jobs}`);
  if (p.in_waiting_packs) parts.push(`${p.in_waiting_packs} already in a waiting pack`);
  return parts.length > 1 ? `${parts[0]} (${parts.slice(1).join("; ")}).` : `${parts[0]}.`;
}

export function unscoredCount(byDecision: Readonly<Record<string, number>>): number {
  return byDecision["(none)"] ?? 0;
}

export type StatusRow = { status: string; before: number; after: number; change: number };

export function statusRows(before: Readonly<Record<string, number>>, after: Readonly<Record<string, number>>): StatusRow[] {
  const keys = [...new Set([...Object.keys(before), ...Object.keys(after)])].sort((a, b) => (after[b] ?? 0) - (after[a] ?? 0) || a.localeCompare(b));
  const rows = keys.map((status) => {
    const b = before[status] ?? 0;
    const a = after[status] ?? 0;
    return { status, before: b, after: a, change: a - b };
  });
  const total = rows.reduce((t, r) => ({ ...t, before: t.before + r.before, after: t.after + r.after }), { status: "Total", before: 0, after: 0, change: 0 });
  return [...rows, { ...total, change: total.after - total.before }];
}

export type Level = "info" | "warn" | "error";
export type TimelineEvent = { id: number; ts: string; step: string; level: Level; message: string };
export type TimelineStep = { step: string; started: string; ended: string; seconds: number; level: Level; events: TimelineEvent[] };

const RANK: Record<Level, number> = { info: 0, warn: 1, error: 2 };

export function timeline(events: readonly TimelineEvent[]): TimelineStep[] {
  const steps: TimelineStep[] = [];
  for (const e of events) {
    const last = steps.at(-1);
    if (last && last.step === e.step) {
      last.events.push(e);
      last.ended = e.ts;
      if (RANK[e.level] > RANK[last.level]) last.level = e.level;
    } else {
      steps.push({ step: e.step, started: e.ts, ended: e.ts, seconds: 0, level: e.level, events: [e] });
    }
  }
  steps.forEach((s, i) => {
    const end = steps[i + 1]?.started ?? s.ended;
    s.seconds = Math.max(0, (Date.parse(end) - Date.parse(s.started)) / 1000);
  });
  return steps;
}

export function duration(seconds: number): string {
  const s = Math.round(seconds);
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
  return `${Math.floor(s / 3600)} h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")} min`;
}

export type RunResultInput = {
  state: string;
  newJobs: number;
  scored: number | null;
  scoreTotal: number | null;
  statusBefore: Readonly<Record<string, number>> | null;
  statusAfter: Readonly<Record<string, number>> | null;
};

export function resultLine(r: RunResultInput): string {
  const toReview = r.statusBefore && r.statusAfter ? (r.statusAfter["Pending Review"] ?? 0) - (r.statusBefore["Pending Review"] ?? 0) : null;
  const parts = [`${r.newJobs} new ${r.newJobs === 1 ? "job" : "jobs"}`];
  if (r.scoreTotal) parts.push(`${r.scored ?? 0} of ${r.scoreTotal} scored`);
  if (toReview !== null) parts.push(`${Math.max(toReview, 0)} to review`);
  const head = r.state === "done" ? "Result" : r.state === "failed" ? "Stopped" : "So far";
  return `${head}: ${parts.join(" · ")}`;
}

export type RunsSearch = { new: "run" | "score" | null; run: string | null };

export function parseRunsSearch(raw: Record<string, unknown>): RunsSearch {
  const n = raw.new;
  const run = raw.run;
  return {
    new: n === "run" || n === "score" ? n : null,
    run: typeof run === "string" && /^[\w-]{1,80}$/.test(run) ? run : null,
  };
}
