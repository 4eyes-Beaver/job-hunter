import type { Run } from "@/api/types";

export const PICKER_RECENT = 10;

const SYDNEY = "Australia/Sydney";

export type RunType = "Scrape + score" | "Score only";

export function runType(run: Pick<Run, "options">): RunType {
  const cats = run.options.categories;
  return Array.isArray(cats) && cats.length > 0 ? "Scrape + score" : "Score only";
}

export function formatDuration(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return "—";
  const s = Math.round(seconds);
  const p = (n: number) => String(n).padStart(2, "0");
  if (s >= 3600) return `${Math.floor(s / 3600)} h ${p(Math.floor((s % 3600) / 60))} m`;
  if (s >= 60) return `${Math.floor(s / 60)} m ${p(s % 60)} s`;
  return `${s} s`;
}

export function runSeconds(run: Pick<Run, "started_at" | "finished_at" | "updated_at" | "state">): number | null {
  const a = Date.parse(run.started_at);
  const b = Date.parse(run.finished_at ?? run.updated_at);
  return Number.isFinite(a) && Number.isFinite(b) && b >= a ? (b - a) / 1000 : null;
}

export function keyCount(run: Pick<Run, "options" | "streams" | "scoring" | "packed_jobs">): string {
  if (runType(run) === "Scrape + score") {
    const n = Object.values(run.streams).reduce((a, s) => a + (s.new_jobs ?? 0), 0);
    return `+${n} new`;
  }
  const n = run.scoring?.imported_jobs ?? run.packed_jobs;
  return n === null || n === undefined ? "— scored" : `${n} scored`;
}

const parts = (d: Date, tz: string) => {
  const f = new Intl.DateTimeFormat("en-AU", { timeZone: tz, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", weekday: "short", hourCycle: "h23" });
  const o: Record<string, string> = {};
  for (const p of f.formatToParts(d)) o[p.type] = p.value;
  const mon = new Intl.DateTimeFormat("en-AU", { timeZone: tz, month: "short" }).format(d);
  const long = new Intl.DateTimeFormat("en-AU", { timeZone: tz, weekday: "long", month: "long" }).formatToParts(d);
  const longOf = (t: string) => long.find((p) => p.type === t)?.value ?? "";
  return { y: o.year ?? "", m: o.month ?? "", d: o.day ?? "", h: o.hour ?? "", min: o.minute ?? "", wd: o.weekday ?? "", mon, weekday: longOf("weekday"), month: longOf("month") };
};

export function sydneyLabel(iso: string): string {
  const d = new Date(iso);
  if (!Number.isFinite(d.getTime())) return iso;
  const p = parts(d, SYDNEY);
  const zone = new Intl.DateTimeFormat("en-AU", { timeZone: SYDNEY, timeZoneName: "short" }).formatToParts(d).find((x) => x.type === "timeZoneName")?.value ?? "";
  return `${p.wd} ${Number(p.d)} ${p.mon}, ${p.h}:${p.min}${zone ? ` ${zone}` : ""}`;
}

function dateForms(d: Date, tz: string): string[] {
  const p = parts(d, tz);
  const dd = Number(p.d), mm = Number(p.m);
  return [`${p.y}-${p.m}-${p.d} ${p.h}:${p.min}`, `${p.d}/${p.m}/${p.y}`, `${dd}/${mm}`, `${p.wd} ${dd} ${p.mon} ${p.y}`, `${p.weekday} ${p.month}`];
}

export function runSearchText(run: Pick<Run, "run_id" | "state" | "options" | "started_at">): string {
  const words = [run.run_id, run.state, runType(run)];
  const d = new Date(run.started_at);
  if (Number.isFinite(d.getTime())) words.push(...dateForms(d, "UTC"), ...dateForms(d, SYDNEY));
  return words.join(" | ").toLowerCase();
}

export function matchesRun(run: Pick<Run, "run_id" | "state" | "options" | "started_at">, query: string): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const text = runSearchText(run);
  return words.every((w) => text.includes(w));
}

export function filterRuns<R extends Pick<Run, "run_id" | "state" | "options" | "started_at">>(runs: readonly R[], query: string): R[] {
  return runs.filter((r) => matchesRun(r, query));
}

export function mergeRuns<R extends Pick<Run, "run_id" | "started_at">>(...lists: readonly (readonly R[] | undefined)[]): R[] {
  const seen = new Map<string, R>();
  for (const l of lists) for (const r of l ?? []) if (!seen.has(r.run_id)) seen.set(r.run_id, r);
  return [...seen.values()].sort((a, b) => b.started_at.localeCompare(a.started_at));
}
