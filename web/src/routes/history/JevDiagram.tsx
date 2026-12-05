import type { JevCall } from "@/api/types";
import { TierChip } from "@/components/job/StatusPill";
import { TONE_FILL, TONE_TEXT, TONE_VAR } from "@/domain/tone";
import { inputCards, OUTCOME_LOOK, outcomeRows, rowCentres, wire, type OutcomeRow } from "@/domain/history";
import { pct } from "@/domain/jev";
import { questionLabel } from "./labels";
import { cn } from "@/lib/cn";

const W = 1000;
const H = 400;
const CARD = { x: 0, w: 230, h: 76 };
const NODE = { x: 390, y: 120, w: 220, h: 160 };
const OUT = { x: 700, w: 300, h: 44 };


export function JevDiagram({ call, threshold, mayBeCut, flowing }: {
  call: JevCall; threshold: number; mayBeCut: boolean; flowing: boolean;
}) {
  const cards = inputCards(call, mayBeCut);
  const rows = outcomeRows(call, threshold);
  const inY = rowCentres(cards.length, 4, H - 8);
  const outY = rowCentres(rows.length, 4, H - 8);
  const nodeMid = NODE.y + NODE.h / 2;
  const winner = rows.find((r) => r.kind === "decision" && r.winner);
  const winTone = winner?.kind === "decision" ? OUTCOME_LOOK[winner.outcome].tone : "quiet";
  const decidedBy = call.deciding_question ? questionLabel(call.deciding_question) : null;
  return (
    <figure className="m-0" data-testid="jev-diagram" data-call={call.id}>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full font-mono" role="img"
        aria-label={`JEV call ${call.id}: ${winner?.kind === "decision" ? OUTCOME_LOOK[winner.outcome].label : "unknown"}, deciding p ${pct(call.deciding_p)}`}>
        {inY.map((y, i) => (
          <path key={`in-${i}`} d={wire(CARD.x + CARD.w, y, NODE.x, nodeMid)} fill="none" stroke="var(--data)"
            strokeOpacity={0.7} strokeWidth={1.5} />
        ))}
        {outY.map((y, i) => {
          const r = rows[i];
          const win = r?.kind === "decision" && r.winner;
          return (
            <path key={`out-${i}`} d={wire(NODE.x + NODE.w, nodeMid, OUT.x, y)} fill="none" data-testid={win ? "winner-wire" : undefined}
              className={cn(win && flowing && "wire-flow")}
              stroke={win ? TONE_VAR[winTone] : "var(--data)"} strokeOpacity={win ? 1 : 0.3} strokeWidth={win ? 4 : 1.25} />
          );
        })}
        {cards.map((c, i) => (
          <foreignObject key={c.id} x={CARD.x} y={(inY[i] ?? 0) - CARD.h / 2} width={CARD.w} height={CARD.h}>
            <div data-testid={`input-${c.id}`}
              className={cn("h-full overflow-hidden rounded-md border bg-card px-3 py-2", c.warn ? "border-amber/70" : "border-line")}>
              <p className="text-xs text-data">{c.title}</p>
              <p className="truncate font-sans text-sm text-ink" title={c.value}>{c.value}</p>
              {c.note && <p className={cn("truncate font-sans text-xs", c.warn ? "text-amber" : "text-dim")} title={c.note}>{c.warn && "▲ "}{c.note}</p>}
            </div>
          </foreignObject>
        ))}
        <rect x={NODE.x} y={NODE.y} width={NODE.w} height={NODE.h} rx={14} className="jev-glow" fill="var(--card)"
          stroke="var(--selected)" strokeWidth={2} />
        <foreignObject x={NODE.x} y={NODE.y} width={NODE.w} height={NODE.h}>
          <div className="grid h-full place-content-center text-center" data-testid="jev-node">
            <p className="text-lg font-semibold text-selected">JEV</p>
            <p className="text-xs text-dim">{call.call_kind === "canary" ? "canary · " : ""}{call.question_set} questions</p>
            <p className="mt-1 text-xs text-ink">{call.model || "model not stored"}</p>
            <p className="mt-2 text-xs text-dim">deciding p</p>
            <p className="num text-xl text-ink" data-testid="deciding-p">{pct(call.deciding_p)}</p>
          </div>
        </foreignObject>
        {rows.map((r, i) => (
          <foreignObject key={rowKey(r)} x={OUT.x} y={(outY[i] ?? 0) - OUT.h / 2} width={OUT.w} height={OUT.h}>
            <OutcomeLine row={r} call={call} />
          </foreignObject>
        ))}
      </svg>
      <figcaption className="mt-1 text-center font-mono text-xs text-dim">
        {decidedBy ? <>decided by <span className="text-ink">{decidedBy}</span> · threshold {threshold}</> : "no deciding answer"}
      </figcaption>
    </figure>
  );
}

const rowKey = (r: OutcomeRow): string => (r.kind === "decision" ? r.outcome : r.kind === "score" ? r.id : "tier");

function OutcomeLine({ row, call }: { row: OutcomeRow; call: JevCall }) {
  const shell = "flex h-full items-center gap-2 rounded-md border px-2.5";
  if (row.kind === "decision") {
    const look = OUTCOME_LOOK[row.outcome];
    return (
      <div data-testid={`outcome-${row.outcome}`} data-winner={row.winner || undefined}
        className={cn(shell, row.winner ? "border-line bg-card-2" : "border-transparent")}>
        <span aria-hidden className={cn("w-4 text-center", row.winner ? TONE_TEXT[look.tone] : "text-dim")}>{look.glyph}</span>
        <span className={cn("w-24 text-sm", row.winner ? "font-semibold text-ink" : "text-dim")}>{look.label.toLowerCase()}</span>
        <Bar p={row.p} tone={row.winner ? TONE_FILL[look.tone] : "bg-dim"} />
        <span className={cn("num w-10 text-right text-sm", row.winner ? "text-ink" : "text-dim")}>{row.winner ? pct(row.p) : "–"}</span>
      </div>
    );
  }
  if (row.kind === "score") {
    return (
      <div data-testid={`outcome-${row.id}`} className={cn(shell, "border-transparent")}>
        <span aria-hidden className="w-4 text-center text-data">◆</span>
        <span className="w-24 text-sm text-dim">{row.label}</span>
        <Bar p={row.value === null ? null : row.value / 100} tone="bg-data" />
        <span className="num w-10 text-right text-sm text-ink">{row.value === null ? "–" : Math.round(row.value)}</span>
      </div>
    );
  }
  return (
    <div data-testid="outcome-tier" className={cn(shell, "border-transparent")}>
      <span aria-hidden className="w-4 text-center text-data">◆</span>
      <span className="w-24 text-sm text-dim">match tier</span>
      <TierChip anzsco={call.anzsco_score} fit={call.fit_score} />
    </div>
  );
}

function Bar({ p, tone }: { p: number | null; tone: string }) {
  return (
    <span className="relative h-2 flex-1 overflow-hidden rounded-full bg-card-2" aria-hidden>
      {p !== null && <span className={cn("absolute inset-y-0 left-0 rounded-full", tone)} style={{ width: `${Math.round(Math.min(1, Math.max(0, p)) * 100)}%` }} />}
    </span>
  );
}
