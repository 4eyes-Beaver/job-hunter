import type { Criterion, Evidence } from "@/api/types";
import { criterionLabel, pct } from "@/domain/jev";
import { cn } from "@/lib/cn";

function Row({ c, threshold, kind }: { c: Criterion; threshold: number; kind: "duty" | "disq" }) {
  const p = c.p ?? 0;
  const label = criterionLabel(c);
  const crossed = c.met;
  const fill = crossed ? (kind === "disq" ? "bg-fail" : "bg-ok") : "bg-bar/60";
  const state = crossed ? (kind === "disq" ? "rejects" : "met") : "below line";
  return (
    <li
      className="grid grid-cols-[1fr_auto_7rem] items-center gap-3 py-1"
      title={`${c.id}: ${c.question}`}
      aria-label={`${label}: ${pct(c.p)}, ${state}`}
    >
      <span className={cn("text-sm", crossed ? "text-ink" : "text-dim")}>
        {crossed && <span aria-hidden className={kind === "disq" ? "mr-1 text-fail" : "mr-1 text-ok"}>{kind === "disq" ? "✕" : "✓"}</span>}
        {label}
      </span>
      <span className={cn("num text-xs", crossed ? "text-ink" : "text-dim")}>{pct(c.p)}</span>
      <span className="relative h-1.5 rounded-full bg-card-2" aria-hidden>
        <span className={cn("absolute inset-y-0 left-0 rounded-full", fill)} style={{ width: `${p * 100}%` }} />
        <span className="absolute -top-1 h-3.5 w-px bg-gold" style={{ left: `${threshold * 100}%` }} />
      </span>
    </li>
  );
}

function Section({ title, rule, items, threshold, kind }: {
  title: string; rule: string; items: Criterion[]; threshold: number; kind: "duty" | "disq";
}) {
  return (
    <section className="mb-4">
      <header className="mb-1 flex items-baseline justify-between">
        <h4 className="text-xs font-semibold tracking-wide text-dim uppercase">{title}</h4>
        <span className="text-xs text-dim">{rule}</span>
      </header>
      <ul>
        {items.map((c) => <Row key={c.id} c={c} threshold={threshold} kind={kind} />)}
      </ul>
    </section>
  );
}

export function EvidenceLadder({ ev }: { ev: Evidence }) {
  const t = ev.threshold.toFixed(2);
  return (
    <div data-testid="evidence-ladder">
      <Section title="Core duties" rule={`Needs ${ev.min_core} at ≥ ${t}`} items={ev.core} threshold={ev.threshold} kind="duty" />
      <Section title="Context duties" rule={`Counted at ≥ ${t}`} items={ev.context} threshold={ev.threshold} kind="duty" />
      <Section title="Disqualifiers" rule={`Any ≥ ${t} rejects`} items={ev.disqualifiers} threshold={ev.threshold} kind="disq" />
      <p className="text-xs text-dim">
        <span className="mr-1 inline-block h-3 w-px translate-y-0.5 bg-gold" aria-hidden /> The gold tick is the {t} threshold.
      </p>
    </div>
  );
}
