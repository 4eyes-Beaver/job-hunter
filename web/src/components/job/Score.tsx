import { cn } from "@/lib/cn";

export function ScoreCell({ value, label }: { value: number | null; label: string }) {
  if (value === null) return <span className="text-dim" aria-label={`${label}: not scored`}>–</span>;
  const v = Math.max(0, Math.min(100, value));
  return (
    <span className="inline-flex items-center justify-end gap-2" aria-label={`${label} ${fmt(value)} out of 100`}>
      <span className="num w-9 text-right text-ink">{fmt(value)}</span>
      <span className="relative h-1.5 w-12 rounded-full bg-card-2" aria-hidden>
        <span className="absolute inset-y-0 left-0 rounded-full bg-bar" style={{ width: `${v}%` }} />
      </span>
    </span>
  );
}

export const fmt = (n: number): string => (Number.isInteger(n) ? String(n) : n.toFixed(1));

export function BigScore({ value, label, primary }: { value: number | null; label: string; primary?: boolean }) {
  return (
    <div className="flex flex-col">
      <span className={cn("num text-xl leading-none", primary ? "text-ink" : "text-ink")}>
        {value === null ? "–" : fmt(value)}
        <span className="ml-0.5 text-sm text-dim">/100</span>
      </span>
      <span className="mt-1 text-xs text-dim">{label}</span>
    </div>
  );
}
