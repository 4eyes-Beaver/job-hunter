import type { ReactNode } from "react";
import type { BarRow } from "@/domain/metrics";
import { cn } from "@/lib/cn";

export function StatTile({ label, value, sub, meter, testid, title, className }: {
  label: string; value: ReactNode; sub?: ReactNode; meter?: number | null; testid?: string; title?: string; className?: string;
}) {
  return (
    <div className={cn("rounded-lg border border-line-strong bg-card p-3", className)} data-testid={testid} title={title}>
      <p className="text-xs font-medium tracking-wide text-dim uppercase">{label}</p>
      <p className="display-num mt-1 text-2xl font-semibold text-ink tabular-nums">{value}</p>
      {meter !== undefined && meter !== null && <Meter value={meter} label={label} />}
      {sub && <p className="mt-1 text-xs leading-5 text-dim">{sub}</p>}
    </div>
  );
}

export function Meter({ value, label }: { value: number; label: string }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return (
    <div role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)}
      className="mt-2 h-1.5 w-full rounded-full bg-line">
      <div className="h-full rounded-full bg-bar" style={{ width: `${pct}%` }} />
    </div>
  );
}

export function BarList({ title, rows, testid, unit = "jobs" }: { title: string; rows: BarRow[]; testid?: string; unit?: string }) {
  return (
    <figure className="pos-panel p-4" aria-label={title} data-testid={testid}>
      <figcaption className="panel-title mb-3">{title}</figcaption>
      {rows.length === 0 ? <p className="text-sm text-dim">No data.</p> : (
        <ul className="space-y-1.5">
          {rows.map((r) => (
            <li key={r.key} className="grid grid-cols-[minmax(7rem,11rem)_1fr_4.5rem_3.5rem] items-center gap-3 text-sm"
              title={`${r.key}: ${r.value} ${unit} (${r.share})`}>
              <span className="truncate text-ink">{r.key}</span>
              <span className="h-2.5 rounded-sm bg-line/60">
                <span className="block h-full rounded-sm bg-bar" style={{ width: `${r.width}%` }} />
              </span>
              <span className="num text-right text-ink tabular-nums">{r.value}</span>
              <span className="num text-right text-xs text-dim tabular-nums">{r.share}</span>
            </li>
          ))}
        </ul>
      )}
    </figure>
  );
}
