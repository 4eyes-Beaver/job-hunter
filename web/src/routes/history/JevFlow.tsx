import { Pause, Play, RotateCcw } from "lucide-react";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { JevCall } from "@/api/types";
import { useJobLanes } from "@/api/queries";
import { SpeedPicker } from "@/components/SpeedPicker";
import { useReplayClock } from "@/components/useReplayClock";
import { Button } from "@/components/ui/button";
import {
  arrivedCount, bezier, boardName, breakdown, buildFlow, countsAt, FLOW_LOOK, FLOW_RESULTS, flowCalls, inFlight, legAt,
  scoreBins, type Breakdown, type FlowBatch, type FlowResult, type Particle, type Pt,
} from "@/domain/jevFlow";
import { speedLabel, type ReplaySpeed } from "@/domain/replay";
import { cn } from "@/lib/cn";
import { updateSettings, useSettings } from "@/lib/settings";

const W = 1200;
const BOARD = { x: 28, w: 210, h: 58, gap: 16 };
const RES = { w: 230, h: 92, gap: 18 };
const HUB = { w: 210, h: 150 };
const resX = W - 28 - RES.w;
const SMOOTH_MAX = 150;

type Geo = { h: number; boardY: number[]; resY: Record<FlowResult, number>; results: FlowResult[]; hubY: number };

function geometry(f: FlowBatch): Geo {
  const results: FlowResult[] = f.totals.unknown > 0 ? [...FLOW_RESULTS] : ["accept", "borderline", "reject"];
  const nb = Math.max(1, f.boards.length);
  const h = Math.max(nb * (BOARD.h + BOARD.gap), results.length * (RES.h + RES.gap), HUB.h) + 48;
  const mid = h / 2;
  const boardY = f.boards.map((_, i) => mid + (i - (nb - 1) / 2) * (BOARD.h + BOARD.gap));
  const resY: Record<FlowResult, number> = { accept: mid, borderline: mid, reject: mid, unknown: mid };
  results.forEach((r, j) => { resY[r] = mid + (j - (results.length - 1) / 2) * (RES.h + RES.gap); });
  return { h, boardY, resY, results, hubY: mid };
}

const boardOut = (g: Geo, i: number, lane = 0): Pt => ({ x: BOARD.x + BOARD.w, y: (g.boardY[i] ?? g.hubY) + lane * BOARD.h * 0.28 });
const hubIn = (g: Geo, lane = 0): Pt => ({ x: W / 2 - HUB.w / 2, y: g.hubY + lane * HUB.h * 0.25 });
const hubOut = (g: Geo, lane = 0): Pt => ({ x: W / 2 + HUB.w / 2, y: g.hubY + lane * HUB.h * 0.25 });
const resIn = (g: Geo, r: FlowResult, lane = 0): Pt => ({ x: resX, y: g.resY[r] + lane * RES.h * 0.28 });

function track(a: Pt, b: Pt): string {
  const mx = (a.x + b.x) / 2;
  return `M${a.x} ${a.y} C${mx} ${a.y} ${mx} ${b.y} ${b.x} ${b.y}`;
}

function particleAt(g: Geo, p: Particle, share: number): { pt: Pt; result: boolean } | null {
  const l = legAt(p, share);
  if (l.leg === "in") return { pt: bezier(boardOut(g, p.board, p.lane), hubIn(g, p.lane * 0.6), l.t), result: false };
  if (l.leg === "hub") {
    const a = hubIn(g, p.lane * 0.6);
    const b = hubOut(g, p.lane * 0.6);
    return { pt: { x: a.x + (b.x - a.x) * l.t, y: a.y }, result: l.t > 0.5 };
  }
  if (l.leg === "out") return { pt: bezier(hubOut(g, p.lane * 0.6), resIn(g, p.result, p.lane), l.t), result: true };
  return null;
}

export function RollingNumber({ value, className, testId, smooth = true }: { value: number; className?: string; testId?: string; smooth?: boolean }) {
  const digits = String(Math.max(0, Math.round(value))).split("");
  return (
    <span className={cn("roll num", !smooth && "is-fast", className)} data-testid={testId} data-value={value} aria-label={String(value)}>
      {digits.map((d, i) => (
        <span key={digits.length - i} className="roll-col" aria-hidden>
          <span className="roll-strip" style={{ transform: `translateY(-${Number(d) * 10}%)` }}>
            {"0123456789".split("").map((n) => <span key={n}>{n}</span>)}
          </span>
        </span>
      ))}
    </span>
  );
}

type Props = { calls: readonly JevCall[]; threshold: number; kind: "ad" | "canary"; runId: string; reducedMotion: boolean };

export function JevFlow({ calls, threshold, kind, runId, reducedMotion }: Props) {
  const rows = useMemo(() => flowCalls(calls, kind), [calls, kind]);
  const flow = useMemo(() => buildFlow(rows, threshold), [rows, threshold]);
  const speed = useSettings().replaySpeed;
  const clock = useReplayClock(speed);
  const { reset } = clock;
  useEffect(() => { reset(); }, [runId, kind, reset]);
  const share = clock.mode === "idle" ? -1 : clock.at / speed;
  const counts = countsAt(flow, clock.mode === "done" ? 1 : share);
  const arrived = clock.mode === "done" ? flow.particles.length : arrivedCount(flow, share);
  const g = useMemo(() => geometry(flow), [flow]);
  const sent = useMemo(() => {
    const out = new Array<number>(flow.boards.length).fill(0);
    for (const p of flow.particles) { if (p.launch <= share) out[p.board] = (out[p.board] ?? 0) + 1; else break; }
    return out;
  }, [flow, share]);
  const flying = inFlight(flow, share).length;

  const onSpeed = (s: ReplaySpeed) => {
    clock.changeLength(s);
    updateSettings({ replaySpeed: s });
  };

  if (!flow.particles.length) {
    return <p className="py-6 text-sm text-dim" data-testid="flow-empty">This run has no {kind === "canary" ? "canary" : "job"} decisions to play.</p>;
  }

  return (
    <div className="space-y-4" data-testid="flow">
      <section aria-label="Batch flow" className="pos-panel flow-stage" data-testid="flow-stage" data-mode={clock.mode} data-reduced={reducedMotion || undefined}>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2 text-xs text-dim" data-testid="flow-transport">
          {clock.mode === "playing" ? (
            <Button size="sm" onClick={clock.pause} data-testid="flow-pause" aria-label="Pause batch flow"><Pause className="size-3.5" aria-hidden /></Button>
          ) : (
            <Button size="sm" variant="primary" onClick={() => clock.play(clock.at)} data-testid="flow-play" aria-label="Play batch flow">
              <Play className="size-3.5" aria-hidden /> Play
            </Button>
          )}
          <Button size="sm" onClick={() => clock.play(0)} data-testid="flow-restart" aria-label="Restart batch flow"><RotateCcw className="size-3.5" aria-hidden /></Button>
          <SpeedPicker id="flow" speed={speed} onSpeed={onSpeed} />
          <input type="range" className="map-scrub mx-1 h-1 min-w-[160px] flex-1" data-testid="flow-scrubber" aria-label="Batch flow position"
            min={0} max={speed} step={10} value={Math.round(clock.mode === "idle" ? 0 : clock.at)}
            aria-valuetext={`${arrived} of ${flow.particles.length} decided`} onChange={(e) => clock.seek(Number(e.target.value))} />
          <span className="num whitespace-nowrap text-ink" data-testid="flow-clock">
            {((clock.mode === "idle" ? 0 : clock.at) / 1000).toFixed(1)} s of {speedLabel(speed)}
          </span>
          <span className="num whitespace-nowrap" data-testid="flow-progress">{arrived} of {flow.particles.length} decided</span>
        </div>
        <FlowCanvasStage flow={flow} g={g} share={share} reducedMotion={reducedMotion} counts={counts} sent={sent} flying={flying} done={arrived} />
      </section>
      <FlowPanels flow={flow} arrived={arrived} />
    </div>
  );
}

function FlowCanvasStage({ flow, g, share, reducedMotion, counts, sent, flying, done }: {
  flow: FlowBatch; g: Geo; share: number; reducedMotion: boolean; counts: Record<FlowResult, number>; sent: number[]; flying: number; done: number;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const colours = useRef<Record<string, string>>({});
  const sprites = useRef(new Map<string, HTMLCanvasElement>());

  useEffect(() => {
    const c = canvas.current;
    const ctx = c?.getContext?.("2d");
    if (!c || !ctx) return;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cw = c.clientWidth;
    const ch = c.clientHeight;
    if (c.width !== Math.round(cw * dpr) || c.height !== Math.round(ch * dpr)) {
      c.width = Math.round(cw * dpr);
      c.height = Math.round(ch * dpr);
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, c.width, c.height);
    const k = (cw / W) * dpr;
    ctx.setTransform(k, 0, 0, k, 0, 0);
    const colour = (v: string): string => (colours.current[v] ??= getComputedStyle(c).getPropertyValue(v).trim() || "#7fe3ff");
    const sprite = (col: string): HTMLCanvasElement => {
      const hit = sprites.current.get(col);
      if (hit) return hit;
      const s = document.createElement("canvas");
      s.width = s.height = 32;
      const sc = s.getContext("2d");
      if (sc) {
        const grd = sc.createRadialGradient(16, 16, 0, 16, 16, 16);
        grd.addColorStop(0, "#ffffff");
        grd.addColorStop(0.18, col);
        grd.addColorStop(0.45, `color-mix(in srgb, ${col} 35%, transparent)`);
        grd.addColorStop(1, "transparent");
        sc.fillStyle = grd;
        sc.fillRect(0, 0, 32, 32);
      }
      sprites.current.set(col, s);
      return s;
    };
    const live = inFlight(flow, share);
    const pre = colour("--selected");
    ctx.globalCompositeOperation = reducedMotion ? "source-over" : "lighter";
    const size = live.length > 400 ? 12 : live.length > 120 ? 18 : 28;
    for (const p of live) {
      const at = particleAt(g, p, share);
      if (!at) continue;
      const col = at.result ? colour(FLOW_LOOK[p.result].cssVar) : pre;
      if (reducedMotion) {
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(at.pt.x, at.pt.y, 3, 0, Math.PI * 2);
        ctx.fill();
        continue;
      }
      const img = sprite(col);
      if (live.length < 800) {
        const span = p.arrive - p.launch;
        for (let i = 3; i >= 1; i--) {
          const back = particleAt(g, p, share - i * span * 0.025);
          if (!back) continue;
          ctx.globalAlpha = 0.18 * (4 - i) / 3;
          const s2 = size * (1 - i * 0.18);
          ctx.drawImage(img, back.pt.x - s2 / 2, back.pt.y - s2 / 2, s2, s2);
        }
      }
      ctx.globalAlpha = 1;
      ctx.drawImage(img, at.pt.x - size / 2, at.pt.y - size / 2, size, size);
    }
    ctx.globalAlpha = 1;
    ctx.globalCompositeOperation = "source-over";
  }, [flow, g, share, reducedMotion]);

  const hubHot = flying > 0;
  return (
    <div className="relative overflow-x-auto px-2 py-2">
      <div className="relative min-w-[900px]">
        <svg viewBox={`0 0 ${W} ${g.h}`} className="block w-full" role="group" aria-label="JEV batch: boards, JEV and results">
          <g className="flow-tracks" aria-hidden>
            {flow.boards.map((b, i) => (
              <g key={b.key}>
                <path className="flow-track-glow" d={track(boardOut(g, i), hubIn(g))} />
                <path className="flow-track" d={track(boardOut(g, i), hubIn(g))} />
              </g>
            ))}
            {g.results.map((r) => (
              <g key={r} style={{ "--tone": `var(${FLOW_LOOK[r].cssVar})` }}>
                <path className="flow-track-glow is-tone" d={track(hubOut(g), resIn(g, r))} />
                <path className="flow-track is-tone" d={track(hubOut(g), resIn(g, r))} />
              </g>
            ))}
          </g>
          {flow.boards.map((b, i) => (
            <FlowBox key={b.key} x={BOARD.x} y={(g.boardY[i] ?? 0) - BOARD.h / 2} w={BOARD.w} h={BOARD.h} tone="--selected" testId="flow-board" data={b.key}
              label={`${boardName(b.key)}: ${b.calls} calls`}>
              <div className="flow-box-body">
                <div className="min-w-0">
                  <p className="flow-l">{boardName(b.key)}</p>
                  <p className="flow-s">{sent[i] ?? 0} sent</p>
                </div>
                <span className="flow-n num" data-testid="flow-board-count">{b.calls}</span>
              </div>
            </FlowBox>
          ))}
          <FlowBox x={W / 2 - HUB.w / 2} y={g.hubY - HUB.h / 2} w={HUB.w} h={HUB.h} tone="--violet" testId="flow-hub" hub hot={hubHot} label={`JEV: ${done} of ${flow.particles.length} decided`}>
            <div className="flow-hub-body">
              <p className="flow-hub-l wide">JEV</p>
              <p className="flow-s"><span className="num text-ink">{done}</span> of <span className="num">{flow.particles.length}</span> decided</p>
              <p className="flow-s"><span className="num">{flying}</span> in flight</p>
            </div>
          </FlowBox>
          {g.results.map((r) => (
            <FlowBox key={r} x={resX} y={g.resY[r] - RES.h / 2} w={RES.w} h={RES.h} tone={FLOW_LOOK[r].cssVar} testId="flow-result" data={r}
              label={`${FLOW_LOOK[r].label}: ${counts[r]} of ${flow.totals[r]}`}>
              <div className="flow-box-body">
                <div className="min-w-0">
                  <p className="flow-l">{FLOW_LOOK[r].label}</p>
                  <p className="flow-s">of {flow.totals[r]}</p>
                </div>
                <RollingNumber value={counts[r]} className="flow-big" testId={`flow-count-${r}`} smooth={flow.particles.length <= SMOOTH_MAX} />
              </div>
            </FlowBox>
          ))}
        </svg>
        <canvas ref={canvas} className="pointer-events-none absolute inset-0 h-full w-full" data-testid="flow-canvas" aria-hidden />
      </div>
    </div>
  );
}

function FlowBox({ x, y, w, h, tone, testId, data, label, hub, hot, children }: {
  x: number; y: number; w: number; h: number; tone: string; testId: string; data?: string; label: string; hub?: boolean; hot?: boolean; children: React.ReactNode;
}) {
  return (
    <g className={cn("flow-box", hub && "is-hub", hot && "is-hot")} data-testid={testId} data-key={data} role="img" aria-label={label}
      style={{ "--tone": `var(${tone})` }}>
      <rect className="flow-box-rect" x={x} y={y} width={w} height={h} rx={hub ? 14 : 10} />
      <foreignObject x={x} y={y} width={w} height={h}>{children}</foreignObject>
    </g>
  );
}


function pctOf(n: number, total: number): string {
  return total ? `${Math.round((n / total) * 100)}%` : "0%";
}

function StackBar({ row }: { row: Breakdown }) {
  return (
    <div className="flex h-2 overflow-hidden rounded-full bg-card-2" aria-hidden>
      {FLOW_RESULTS.map((r) => row[r] > 0 && (
        <span key={r} style={{ width: `${(row[r] / row.total) * 100}%`, background: `var(${FLOW_LOOK[r].cssVar})` }} />
      ))}
    </div>
  );
}

const BreakdownPanel = memo(function BreakdownPanel({ title, column, rows, testId, name, note }: { title: string; column: string; rows: Breakdown[]; testId: string; name: (k: string) => string; note?: string }) {
  return (
    <figure className="pos-panel p-4" aria-label={title} data-testid={testId}>
      <figcaption className="panel-title mb-3">{title}</figcaption>
      <table className="w-full text-left text-xs">
        <thead className="text-dim">
          <tr>
            <th className="pb-1 font-medium">{column}</th>
            {FLOW_RESULTS.map((r) => <th key={r} className="pb-1 text-right font-medium" style={{ color: `var(${FLOW_LOOK[r].cssVar})` }}>{FLOW_LOOK[r].label}</th>)}
            <th className="pb-1 text-right font-medium">Total</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key} data-testid={`${testId}-row`} data-key={row.key}>
              <td className="py-1 pr-2">
                <p className="truncate text-ink" title={row.key}>{name(row.key)}</p>
                <StackBar row={row} />
              </td>
              {FLOW_RESULTS.map((r) => <td key={r} className="num py-1 text-right text-ink" data-result={r}>{row[r]}</td>)}
              <td className="num py-1 text-right text-ink">{row.total}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {note && <p className="mt-2 text-xs text-dim">{note}</p>}
    </figure>
  );
});

const TotalsPanel = memo(function TotalsPanel({ flow }: { flow: FlowBatch }) {
  const total = flow.particles.length;
  return (
    <figure className="pos-panel p-4" aria-label="Batch totals" data-testid="flow-totals">
      <figcaption className="panel-title mb-3">Batch totals</figcaption>
      <p className="mb-3 text-xs text-dim"><span className="display-num text-2xl text-ink" data-testid="flow-total">{total}</span> decisions in this batch</p>
      <ul className="space-y-2">
        {FLOW_RESULTS.map((r) => (
          <li key={r} data-testid={`flow-total-${r}`} data-n={flow.totals[r]}>
            <div className="mb-1 flex items-baseline justify-between text-xs">
              <span style={{ color: `var(${FLOW_LOOK[r].cssVar})` }}>{FLOW_LOOK[r].label}</span>
              <span className="num text-ink">{flow.totals[r]} <span className="text-dim">· {pctOf(flow.totals[r], total)}</span></span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-card-2" aria-hidden>
              <span className="block h-full rounded-full" style={{ width: pctOf(flow.totals[r], total), background: `var(${FLOW_LOOK[r].cssVar})` }} />
            </div>
          </li>
        ))}
      </ul>
    </figure>
  );
});

const ScorePanel = memo(function ScorePanel({ flow }: { flow: FlowBatch }) {
  const [score, setScore] = useState<"fit_score" | "anzsco_score">("fit_score");
  const { bins, missing } = useMemo(() => scoreBins(flow.particles, score), [flow, score]);
  const seg = (on: boolean) => cn("px-2 py-0.5 text-xs first:rounded-l-md last:rounded-r-md", on ? "bg-card-2 text-ink" : "text-dim hover:text-ink");
  return (
    <figure className="pos-panel p-4" aria-label="Score distribution" data-testid="flow-scores">
      <figcaption className="panel-title mb-3 flex items-center gap-2">
        Score distribution
        <span role="radiogroup" aria-label="Score" className="ml-auto inline-flex divide-x divide-line rounded-md border border-line-strong bg-card">
          <button type="button" role="radio" aria-checked={score === "fit_score"} data-testid="flow-score-fit" className={seg(score === "fit_score")} onClick={() => setScore("fit_score")}>Fit</button>
          <button type="button" role="radio" aria-checked={score === "anzsco_score"} data-testid="flow-score-anzsco" className={seg(score === "anzsco_score")} onClick={() => setScore("anzsco_score")}>ANZSCO</button>
        </span>
      </figcaption>
      <div style={{ height: 200 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={bins} margin={{ left: 0, right: 8 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="key" interval={0} tick={{ fill: "var(--dim)", fontSize: 11 }} stroke="var(--line)" />
            <YAxis allowDecimals={false} tick={{ fill: "var(--dim)", fontSize: 12 }} stroke="var(--line)" />
            <Tooltip cursor={{ fill: "var(--row-hover)" }} contentStyle={{ background: "var(--card-2)", border: "1px solid var(--line)", color: "var(--ink)", fontSize: 12 }} />
            {FLOW_RESULTS.map((r) => (
              <Bar key={r} dataKey={r} name={FLOW_LOOK[r].label} stackId="r" fill={`var(${FLOW_LOOK[r].cssVar})`} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-1 text-xs text-dim" data-testid="flow-scores-missing">{missing ? `${missing} call(s) have no ${score === "fit_score" ? "fit" : "ANZSCO"} score (failed or not scored).` : "Score bins of 10 points, 0–100."}</p>
      <table className="sr-only">
        <caption>Score distribution</caption>
        <tbody>{bins.map((b) => <tr key={b.key}><th>{b.key}</th><td>{b.total}</td></tr>)}</tbody>
      </table>
    </figure>
  );
});

const CLOCK = new Intl.DateTimeFormat("en-AU", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
const hhmmss = (ts: string): string => {
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? ts : CLOCK.format(d);
};

const LogLine = memo(function LogLine({ p }: { p: Particle }) {
  return (
    <li data-testid="flow-log-line" data-result={p.result} className="flex gap-3 rounded px-2">
      <span className="text-dim">{hhmmss(p.call.created_at)}</span>
      <span className="w-20 shrink-0 truncate text-ink/80">{boardName(p.call.source)}</span>
      <span className="min-w-0 flex-1 truncate text-dim" title={`${p.call.title} · ${p.call.company}`}>{p.call.title || p.call.ref_id} · {p.call.company}</span>
      <span className="w-20 shrink-0 text-right" style={{ color: `var(${FLOW_LOOK[p.result].cssVar})` }}>{FLOW_LOOK[p.result].label}</span>
      <span className="num w-10 shrink-0 text-right text-dim" title="Fit score">{p.call.fit_score === null ? "–" : Math.round(p.call.fit_score)}</span>
    </li>
  );
});

const StreamLog = memo(function StreamLog({ flow, arrived }: { flow: FlowBatch; arrived: number }) {
  const MAX = 100;
  const shown = flow.particles.slice(Math.max(0, arrived - MAX), arrived).reverse();
  return (
    <section aria-label="Decision stream" className="pos-panel flex min-h-0 flex-col" data-testid="flow-log">
      <header className="flex items-center gap-3 border-b border-line px-4 py-2 text-xs text-dim">
        <h2 className="label-wide text-ink">Decision stream</h2>
        <span className="num" data-testid="flow-log-count">{arrived} of {flow.particles.length}</span>
        {arrived > MAX && <span>· newest {MAX} shown</span>}
      </header>
      <ol className="max-h-64 overflow-auto px-2 py-1.5 font-mono text-xs leading-5">
        {arrived === 0 && <li className="px-2 py-2 text-dim">Press Play. Each decision shows here when it lands.</li>}
        {shown.map((p) => <LogLine key={p.call.id} p={p} />)}
      </ol>
    </section>
  );
});

function FlowPanels({ flow, arrived }: { flow: FlowBatch; arrived: number }) {
  const boards = useMemo(() => flow.boards.map((b) => b.key), [flow]);
  const lanes = useJobLanes(boards, true);
  const byBoard = useMemo(() => breakdown(flow.particles, (p) => p.call.source || "(none)"), [flow]);
  const byLane = useMemo(() => {
    const m = lanes.data?.lanes;
    return m ? breakdown(flow.particles, (p) => m.get(`${p.call.base_url}|${p.call.ref_id}`) ?? "(not in register)") : [];
  }, [flow, lanes.data]);
  const laneNote = lanes.isError ? "Could not load the lanes from the register."
    : lanes.isPending ? "Loading the lanes from the register…"
    : lanes.data && lanes.data.total > lanes.data.loaded ? `Lanes come from the first ${lanes.data.loaded} of ${lanes.data.total} register rows on these boards.`
    : "Lane: the job's lane in the register (GET /api/jobs/v2).";
  return (
    <div className="space-y-4" data-testid="flow-panels">
      <StreamLog flow={flow} arrived={arrived} />
      <div className="grid gap-4 xl:grid-cols-2">
        <TotalsPanel flow={flow} />
        <ScorePanel flow={flow} />
        <BreakdownPanel title="Results by board" column="Board" rows={byBoard} testId="flow-by-board" name={boardName} />
        <BreakdownPanel title="Results by lane" column="Lane" rows={byLane} testId="flow-by-lane" name={(k) => k} note={laneNote} />
      </div>
    </div>
  );
}
