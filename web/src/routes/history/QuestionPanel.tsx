import type { JevCall, JevCallDetail } from "@/api/types";
import { flagLabel } from "@/domain/health";
import { familyLabel, pct } from "@/domain/jev";
import { cn } from "@/lib/cn";

const GROUP = { context: "context", core: "core duty", disqualifier: "disqualifier", family: "family", fs: "employer" } as const;

export function QuestionPanel({ detail, call }: { detail: JevCallDetail; call: JevCall }) {
  const t = detail.threshold;
  const pair = detail.pair;
  const latency = [call.latency_ms, pair?.latency_ms ?? null].filter((n): n is number => n !== null);
  const tokens = [call.tokens, pair?.tokens ?? null].filter((n): n is number => n !== null);
  return (
    <details className="rounded-md border border-line bg-card" data-testid="question-panel">
      <summary className="cursor-pointer px-4 py-2.5 text-sm text-ink">
        16 ad questions, latency, tokens and Check scoring
        {detail.flags.length > 0 && <span className="ml-2 rounded border border-amber/60 px-1 text-xs text-amber">▲ Check scoring ({detail.flags.length})</span>}
      </summary>
      <div className="grid gap-4 border-t border-line p-4 lg:grid-cols-[1fr_260px]">
        <ol className="space-y-1.5" aria-label="Ad questions">
          {detail.questions.map((q) => (
            <li key={q.id} data-testid="question-row" data-question={q.id} data-passes={q.passes || undefined}
              className="grid grid-cols-[96px_1fr_180px_44px] items-center gap-2 text-sm">
              <span className="text-xs text-dim">{GROUP[q.group]}</span>
              <span className={cn("truncate", q.passes ? "text-ink" : "text-dim")} title={q.label}>{q.label}</span>
              {q.group === "family" ? (
                <span className="truncate text-xs text-ink" title={q.choice ?? ""}>{q.choice ? familyLabel(q.choice) : "–"}</span>
              ) : (
                <span className="relative h-2 rounded-full bg-card-2" aria-hidden>
                  {q.p !== null && <span className={cn("absolute inset-y-0 left-0 rounded-full", q.passes ? "bg-data" : "bg-bar")} style={{ width: `${Math.round(q.p * 100)}%` }} />}
                  <span className="absolute -inset-y-1 w-0.5 bg-selected" style={{ left: `${t * 100}%` }} data-testid="threshold-mark" />
                </span>
              )}
              <span className="num text-right text-xs text-ink">{pct(q.p)}</span>
            </li>
          ))}
        </ol>
        <dl className="space-y-2 text-sm">
          <Item k="Threshold">{t} <span className="text-dim">(the cyan line)</span></Item>
          <Item k="Latency">{latency.length ? `${latency.join(" + ")} ms` : "–"}</Item>
          <Item k="Tokens">{tokens.length ? tokens.map((n) => n.toLocaleString("en-AU")).join(" + ") : "–"}</Item>
          <Item k="Request hash"><span className="num">{call.request_hash || "–"}</span></Item>
          <Item k="Check scoring">
            {detail.flags.length === 0 ? <span className="text-dim">No flags for this job in this run.</span> : (
              <ul className="space-y-1" data-testid="call-flags">
                {detail.flags.map((f) => <li key={f.flag} className="text-amber">▲ {flagLabel(f.flag)}: <span className="text-ink">{f.detail}</span></li>)}
              </ul>
            )}
          </Item>
        </dl>
      </div>
    </details>
  );
}

function Item({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-dim">{k}</dt>
      <dd className="text-ink">{children}</dd>
    </div>
  );
}
