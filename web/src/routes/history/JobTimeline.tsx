import { Link } from "@tanstack/react-router";
import type { JevCall } from "@/api/types";
import { OUTCOME_LOOK, timeline } from "@/domain/history";
import { cn } from "@/lib/cn";

export const when = (iso: string): string =>
  new Date(iso).toLocaleString("en-AU", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZoneName: "short" });

export function JobTimeline({ calls, threshold, current }: { calls: readonly JevCall[]; threshold: number; current: number }) {
  const points = timeline(calls, threshold);
  if (points.length === 0) return <p className="text-sm text-dim">No working ad call for this job yet.</p>;
  const w = 320, h = 72, pad = 8;
  const x = (i: number) => (points.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / (points.length - 1));
  const y = (v: number) => h - pad - (v / 100) * (h - 2 * pad);
  const line = (key: "anzsco" | "fit") =>
    points.flatMap((p, i) => (p[key] === null ? [] : [`${i === 0 ? "M" : "L"}${x(i)} ${y(p[key] ?? 0)}`])).join(" ");
  return (
    <div className="grid gap-4 lg:grid-cols-[340px_1fr]" data-testid="job-timeline">
      <figure className="m-0">
        <svg viewBox={`0 0 ${w} ${h}`} className="w-full" role="img" aria-label="ANZSCO and fit per run">
          <line x1={0} x2={w} y1={y(60)} y2={y(60)} stroke="var(--line)" strokeDasharray="3 3" />
          <path d={line("anzsco")} fill="none" stroke="var(--data)" strokeWidth={2} />
          <path d={line("fit")} fill="none" stroke="var(--violet)" strokeWidth={2} />
          {points.map((p, i) => (
            <circle key={p.id} cx={x(i)} cy={y(p.anzsco ?? 0)} r={p.id === current ? 4.5 : 3}
              fill={p.id === current ? "var(--selected)" : "var(--data)"} />
          ))}
        </svg>
        <figcaption className="text-xs text-dim">
          <span className="text-data">━</span> ANZSCO · <span className="text-violet">━</span> fit · dashed line 60
        </figcaption>
      </figure>
      <ol className="space-y-1 text-sm">
        {points.map((p) => {
          const look = OUTCOME_LOOK[p.outcome];
          return (
            <li key={p.id} data-testid="timeline-point" data-current={p.id === current || undefined}
              className={cn("grid grid-cols-[1fr_auto_auto_auto_auto] items-center gap-3 rounded px-2 py-1", p.id === current && "bg-row-selected")}>
              <Link to="/history/$callId" params={{ callId: String(p.id) }} className="min-w-0 truncate text-ink hover:underline">
                <span className="num">{p.run}</span>{p.kind === "canary" && <span className="ml-1 text-xs text-dim">canary</span>}
                <span className="ml-2 text-xs text-dim">{when(p.at)}</span>
              </Link>
              <span className={cn("text-xs", look.tone === "ok" ? "text-ok" : look.tone === "neutral" ? "text-ink" : look.tone === "warn" ? "text-amber" : "text-dim")}>{look.glyph} {look.label}</span>
              <span className="num text-xs text-ink" title="ANZSCO">A {p.anzsco === null ? "–" : Math.round(p.anzsco)}</span>
              <span className="num text-xs text-ink" title="Fit to candidate">F {p.fit === null ? "–" : Math.round(p.fit)}</span>
              <span className="num w-14 text-right text-xs text-dim" title="ANZSCO change from the run before">
                {p.shift === null ? "Δ –" : `Δ ${p.shift > 0 ? "+" : ""}${p.shift.toFixed(1)}`}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
