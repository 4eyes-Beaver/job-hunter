import type { Bucket, Funnel } from "@/api/types";

const NF = new Intl.NumberFormat("en-AU");

export function fmtInt(n: number | null | undefined): string {
  return n === null || n === undefined ? "–" : NF.format(n);
}

export function fmtPct(r: number | null | undefined, digits?: number): string {
  if (r === null || r === undefined || !Number.isFinite(r)) return "–";
  const d = digits ?? (r * 100 < 10 && r > 0 ? 1 : 0);
  if (r > 0 && r * 100 < 10 ** -d) return `<${(10 ** -d).toFixed(d)}%`;
  return `${(r * 100).toFixed(d)}%`;
}

export type FunnelStep = { id: string; label: string; n: number; value: string; conv: string | null; convTitle: string | null };

export function funnelSteps(f: Funnel): FunnelStep[] {
  const steps: [string, string, number, string][] = [
    ["total", "In view", f.total, "Jobs in the register for this time range"],
    ["scored", "Scored", f.scored, "Jobs with a JEV or fit score"],
    ["accepted", "Accepted", f.accepted, "Jobs the scorer or you kept for review"],
    ["applied", "Applied", f.applied, "Applications you made"],
    ["interview", "Interview", f.interview, "Applications that reached an interview"],
  ];
  return steps.map(([id, label, n], i) => {
    const prev = i ? steps[i - 1] : null;
    const conv = prev && prev[2] > 0 ? n / prev[2] : null;
    return {
      id, label, n, value: fmtInt(n),
      conv: prev ? fmtPct(conv) : null,
      convTitle: prev ? `${fmtInt(n)} of ${fmtInt(prev[2])} ${prev[1].toLowerCase()}` : null,
    };
  });
}

export type BarRow = { key: string; n: number; value: string; share: string; width: number };

export function barRows(buckets: readonly Bucket[], top = 8): BarRow[] {
  const sorted = [...buckets].sort((a, b) => b.n - a.n);
  const head = sorted.slice(0, top);
  const rest = sorted.slice(top).reduce((s, b) => s + b.n, 0);
  const rows = rest > 0 ? [...head, { key: "Other", n: rest }] : head;
  const total = sorted.reduce((s, b) => s + b.n, 0);
  const max = Math.max(1, ...rows.map((r) => r.n));
  return rows.map((r) => ({
    key: r.key, n: r.n, value: fmtInt(r.n),
    share: total ? fmtPct(r.n / total) : "–",
    width: r.n > 0 ? Math.max(1, (r.n / max) * 100) : 0,
  }));
}

export function fmtTick(n: number): string {
  if (Math.abs(n) >= 1000) return `${NF.format(Math.round(n / 100) / 10)}k`;
  return NF.format(n);
}
