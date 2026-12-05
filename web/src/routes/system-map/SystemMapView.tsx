import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw, Square, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import type { RunEvent } from "@/api/types";
import { SpeedPicker } from "@/components/SpeedPicker";
import { Button } from "@/components/ui/button";
import {
  buildTimeline, frameAt, hms, nextStep, prevStep, rescale, speedLabel, stepPositions, toReal,
  type Frame, type Lamp, type ReplaySpeed, type Timeline, type TimedEvent,
} from "@/domain/replay";
import { formatDuration } from "@/domain/runPicker";
import {
  countText, EDGES, MAP_H, MAP_W, NODE_H, NODES, nodeLabel, nodesForEvent, stageY, STAGES,
  type Count, type MapData, type MapLink, type MapNode, type NodeId, type NodeTone,
} from "@/domain/systemMap";
import { isTypingTarget } from "@/domain/triage";
import { TONE_VAR } from "@/domain/tone";
import { cn } from "@/lib/cn";
import { updateSettings, useSettings } from "@/lib/settings";
import { edgePoints, roundedPath } from "./geometry";

const HOT = 0.02;
const toneVar = (t: NodeTone): string => (t === "accent" ? "var(--selected)" : TONE_VAR[t]);
const clock = (ts: string | number): string => {
  const d = new Date(ts);
  return Number.isNaN(d.getTime()) ? String(ts) : d.toLocaleTimeString("en-AU", { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
};

export type ReplayMode = "live" | "playing" | "paused" | "done";

type Props = {
  data: MapData;
  events: readonly RunEvent[];
  reducedMotion: boolean;
  onNavigate: (link: MapLink) => void;
  autoReplay?: boolean;
  initialNode?: NodeId | null;
  picker?: ReactNode;
};

function speedNote(tl: Timeline): string {
  const real = tl.clock.end - tl.clock.start;
  const x = tl.clock.length ? real / tl.clock.length : 1;
  const secs = `${(tl.clock.length / 1000).toFixed(tl.clock.length % 1000 ? 1 : 0)} s`;
  if (x > 1.05) return `${formatDuration(real / 1000)} in ${secs} (×${Math.round(x).toLocaleString("en-AU")})`;
  if (x < 0.95) return `${formatDuration(real / 1000)} slowed to ${secs}`;
  return `${formatDuration(real / 1000)} at real speed`;
}

export function SystemMapView({ data, events, reducedMotion, onNavigate, autoReplay, initialNode = null, picker }: Props) {
  const [selected, setSelected] = useState<NodeId | null>(initialNode);
  const [mode, setMode] = useState<ReplayMode>("live");
  const [at, setAt] = useState(0);
  const run = data.run;
  const runKey = run?.run_id ?? null;
  const speed = useSettings().replaySpeed;
  const tl = useMemo(() => (run ? buildTimeline(run, events, speed) : null), [run, events, speed]);
  const len = tl?.clock.length ?? 0;
  const steps = useMemo(() => (tl ? stepPositions(tl) : []), [tl]);

  const [seenKey, setSeenKey] = useState(runKey);
  if (seenKey !== runKey) {
    setSeenKey(runKey);
    setMode("live");
    setAt(0);
  }

  const raf = useRef(0);
  const base = useRef({ a: 0, t: 0 });
  const lenRef = useRef(len);
  useEffect(() => { lenRef.current = len; }, [len]);
  const tick = useCallback(function tick() {
    const end = lenRef.current;
    const next = Math.min(end, base.current.a + performance.now() - base.current.t);
    setAt(next);
    if (next >= end) {
      raf.current = 0;
      setMode("done");
      return;
    }
    raf.current = requestAnimationFrame(tick);
  }, []);
  const halt = useCallback(() => {
    if (raf.current) cancelAnimationFrame(raf.current);
    raf.current = 0;
  }, []);
  useEffect(() => halt, [runKey, halt]);

  const playFrom = useCallback((from: number) => {
    if (!tl) return;
    halt();
    lenRef.current = len;
    const a0 = from >= len ? 0 : Math.max(0, from);
    base.current = { a: a0, t: performance.now() };
    setAt(a0);
    setMode("playing");
    raf.current = requestAnimationFrame(tick);
  }, [tl, halt, len, tick]);
  const changeSpeed = useCallback((next: ReplaySpeed) => {
    if (next === speed) return;
    const a = rescale(at, len || speed, next);
    lenRef.current = next;
    base.current = { a, t: performance.now() };
    setAt(a);
    updateSettings({ replaySpeed: next });
  }, [speed, at, len]);
  const pause = useCallback(() => {
    halt();
    setMode("paused");
  }, [halt]);
  const stop = useCallback(() => {
    halt();
    setMode("live");
    setAt(0);
  }, [halt]);
  const seek = useCallback((a: number) => {
    halt();
    const v = Math.max(0, Math.min(len, a));
    setAt(v);
    setMode(v >= len ? "done" : "paused");
  }, [halt, len]);

  const auto = useRef(false);
  useEffect(() => {
    if (autoReplay && !auto.current && tl) {
      auto.current = true;
      playFrom(0);
    }
  }, [autoReplay, tl, playFrom]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isTypingTarget(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "r" || e.key === "R") {
        e.preventDefault();
        playFrom(0);
      } else if (e.key === " " && tl) {
        if (e.target instanceof Element && e.target.closest("button, [role=button], input")) return;
        e.preventDefault();
        if (mode === "playing") pause();
        else playFrom(at);
      } else if (e.key === "Escape") {
        if (mode !== "live") stop();
        else setSelected(null);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [playFrom, pause, stop, mode, at, tl]);

  const frame = useMemo(() => (tl && mode !== "live" ? frameAt(tl, at) : null), [tl, mode, at]);
  const cursor = frame?.cursor ?? -1;
  const consoleRef = useRef<HTMLOListElement>(null);
  useEffect(() => {
    consoleRef.current?.querySelector<HTMLElement>("[aria-current='step']")?.scrollIntoView?.({ block: "nearest" });
  }, [cursor]);

  const node = selected ? NODES.find((n) => n.id === selected) : undefined;
  const lines: readonly TimedEvent[] = tl?.events ?? [];
  const current = cursor >= 0 ? lines[cursor] : undefined;
  const replaying = mode !== "live";

  return (
    <div className={cn("grid min-h-0 flex-1 gap-4 p-6", node ? "grid-cols-[minmax(0,1fr)_300px]" : "grid-cols-1")}>
      <div className="flex min-h-0 min-w-0 flex-col gap-4">
        <section aria-label="Pipeline map" className="pos-panel" data-testid="system-map" data-replay={mode}>
          <header className="tone-head flex flex-wrap items-center gap-3 rounded-t-[inherit] px-4 py-2.5" style={{ "--tone": "var(--selected)" }}>
            <span className={cn("lamp", mode === "playing" && !reducedMotion && "lamp-live")} aria-hidden />
            <h2 className="label-wide text-xs text-ink">Pipeline</h2>
            <span className="text-xs text-dim">
              {run ? <>Run <span className="num text-ink">{run.run_id}</span> · {run.state}{run.finished_at ? ` · ${clock(run.finished_at)}` : ""}</> : "No run yet"}
            </span>
            <span className="ml-auto flex items-center gap-2">
              {picker}
              {replaying ? (
                <Button size="sm" onClick={stop} data-testid="map-replay-stop" aria-keyshortcuts="Escape" title="Back to today's counts">
                  <Square className="size-3.5" aria-hidden /> Live counts <kbd className="ml-1 font-mono text-[11px] text-dim">Esc</kbd>
                </Button>
              ) : (
                <Button size="sm" variant="primary" onClick={() => playFrom(0)} disabled={!tl} data-testid="map-replay" aria-keyshortcuts="R"
                  title={tl ? `Replay this run on the map in ${speedLabel(speed)}` : "No run to replay"}>
                  <Play className="size-3.5" aria-hidden /> Replay run <kbd className="ml-1 font-mono text-[11px] opacity-70">R</kbd>
                </Button>
              )}
            </span>
          </header>
          {tl && <Transport tl={tl} at={at} mode={mode} steps={steps} speed={speed} onSpeed={changeSpeed}
            onPlay={() => playFrom(at)} onPause={pause} onRestart={() => playFrom(0)} onSeek={seek} />}
          <div className="overflow-auto">
            <svg viewBox={`0 0 ${MAP_W} ${MAP_H}`} className="block w-full min-w-[720px]" role="group" aria-label="How a job moves through job_hunter">
              <defs>
                <marker id="map-ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                  <path d="M0 0 L8 4 L0 8 z" fill="var(--line-strong)" />
                </marker>
              </defs>
              <g>
                {STAGES.map((s) => (
                  <g key={s.id}>
                    <rect className="map-grp" x={128} y={s.y - 31} width={1260} height={62} rx={10} />
                    <text className="map-grp-l" x={20} y={s.y + 1}>{s.label}</text>
                    <text className="map-grp-n" x={20} y={s.y + 15}>{s.note}</text>
                  </g>
                ))}
              </g>
              <g>
                {EDGES.map((e) => {
                  const d = roundedPath(edgePoints(e));
                  const h = frame ? Math.min(frame.heat[e.from] ?? 0, frame.heat[e.to] ?? 0) : 0;
                  return (
                    <g key={`${e.from}-${e.to}`}>
                      <path className={cn("map-edge", e.dash && "is-dash", e.off && "is-off")} d={d} markerEnd="url(#map-ah)" />
                      <path className="map-trail" d={d} style={h > HOT ? { strokeOpacity: (h * 0.9).toFixed(3) } : undefined} />
                      {e.label && e.labelAt && <text className="map-e-lab" x={e.labelAt[0]} y={e.labelAt[1]}>{e.label}</text>}
                    </g>
                  );
                })}
              </g>
              <g>
                {NODES.map((n) => (
                  <MapNodeBox key={n.id} n={n} data={data} frame={frame} tl={tl} selected={n.id === selected} onOpen={() => setSelected(n.id)} />
                ))}
              </g>
            </svg>
          </div>
        </section>
        <MapConsole lines={lines} cursor={cursor} mode={mode} runId={run?.run_id ?? null} consoleRef={consoleRef}
          onPick={(i) => { const s = lines[i]; if (tl && s) seek(Math.round(((s.t - tl.clock.start) / Math.max(1, tl.clock.end - tl.clock.start)) * tl.clock.length)); }} />
        <p className="sr-only" aria-live="polite" data-testid="map-live">{current ? `${current.event.step}: ${current.event.message}` : ""}</p>
      </div>
      {node && <SidePanel n={node} data={data} events={events} onClose={() => setSelected(null)} onNavigate={onNavigate} />}
    </div>
  );
}

function Transport({ tl, at, mode, steps, speed, onSpeed, onPlay, onPause, onRestart, onSeek }: {
  tl: Timeline; at: number; mode: ReplayMode; steps: readonly number[]; speed: ReplaySpeed; onSpeed: (s: ReplaySpeed) => void;
  onPlay: () => void; onPause: () => void; onRestart: () => void; onSeek: (a: number) => void;
}) {
  const total = tl.clock.end - tl.clock.start;
  const shown = mode === "live" ? 0 : at;
  const label = `${hms(toReal(tl.clock, shown) - tl.clock.start)} of ${hms(total)}`;
  return (
    <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2 text-xs text-dim" data-testid="map-transport">
      {mode === "playing" ? (
        <Button size="sm" onClick={onPause} data-testid="map-pause" aria-label="Pause replay" aria-keyshortcuts="Space"><Pause className="size-3.5" aria-hidden /></Button>
      ) : (
        <Button size="sm" onClick={onPlay} data-testid="map-play" aria-label="Play replay" aria-keyshortcuts="Space"><Play className="size-3.5" aria-hidden /></Button>
      )}
      <Button size="sm" onClick={onRestart} data-testid="map-restart" aria-label="Restart replay" aria-keyshortcuts="R"><RotateCcw className="size-3.5" aria-hidden /></Button>
      <Button size="sm" onClick={() => onSeek(prevStep(steps, shown))} data-testid="map-step-prev" aria-label="Previous step"><ChevronLeft className="size-3.5" aria-hidden /></Button>
      <Button size="sm" onClick={() => onSeek(nextStep(steps, shown))} data-testid="map-step-next" aria-label="Next step"><ChevronRight className="size-3.5" aria-hidden /></Button>
      <SpeedPicker id="map" speed={speed} onSpeed={onSpeed} />
      <input type="range" className="map-scrub mx-1 h-1 min-w-[160px] flex-1" data-testid="map-scrubber" aria-label="Replay position"
        min={0} max={tl.clock.length} step={10} value={Math.round(shown)} aria-valuetext={label}
        onChange={(e) => onSeek(Number(e.target.value))} />
      <span className="num whitespace-nowrap text-right text-ink" data-testid="map-clock">{label}</span>
      <span className="num" data-testid="map-speed">{speedNote(tl)}</span>
      {tl.estimated.length > 0 && (
        <span data-testid="map-estimated" title={tl.estimated.join("\n")} aria-label={`Estimated timeline: ${tl.estimated.join(" ")}`}
          className="rounded border border-amber/60 px-1.5 py-0.5 text-[11px] text-amber">estimated timeline</span>
      )}
    </div>
  );
}

const LAMP_WORD: Record<Lamp, string> = { skipped: "not in this run", queued: "queued", running: "running", done: "done", failed: "failed" };

function replayCount(n: MapNode, c: Count, frame: Frame | null, tl: Timeline | null): Count {
  if (!frame || !tl) return c;
  const v = frame.values[n.id];
  const lamp = frame.lamps[n.id];
  let sub = c.sub;
  if (n.id === "cards" && tl.cards.length) sub = `${frame.cardsRunning} running · ${frame.cardsDone} of ${tl.cards.length} done`;
  else if (lamp && v === undefined) sub = LAMP_WORD[lamp];
  else if (lamp && (lamp === "running" || lamp === "failed")) sub = LAMP_WORD[lamp];
  return { ...c, sub, ...(v !== undefined ? { value: v, missing: undefined } : {}) };
}

function MapNodeBox({ n, data, frame, tl, selected, onOpen }: {
  n: MapNode; data: MapData; frame: Frame | null; tl: Timeline | null; selected: boolean; onOpen: () => void;
}) {
  const c = replayCount(n, n.count(data), frame, tl);
  const lamp = frame?.lamps[n.id];
  const h = frame?.heat[n.id] ?? 0;
  const y = stageY(n.stage);
  const x0 = n.x - n.w / 2;
  const text = countText(c);
  const tone = c.fail ? "fail" : n.tone;
  const toned = tone !== "neutral" && tone !== "quiet";
  const onKey = (e: ReactKeyboardEvent<SVGGElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onOpen();
    }
  };
  return (
    <g className={cn("map-node", selected && "is-sel", c.dim && "is-off", c.fail && "is-fail", h > HOT && "is-hot")}
      role="button" tabIndex={0} data-testid="map-node" data-node={n.id} data-lamp={lamp}
      aria-label={`${n.label}: ${text}${c.value === null && c.missing ? ` (${c.missing})` : ""}. ${c.sub}. Open details.`}
      aria-pressed={selected} onClick={onOpen} onKeyDown={onKey}
      style={{ "--tone": toneVar(tone), "--h": h > HOT ? h.toFixed(3) : "0" }}>
      <title>{n.label}</title>
      <rect className="box" x={x0} y={y - NODE_H / 2} width={n.w} height={NODE_H} rx={7} />
      {toned && <rect className="tick" x={x0} y={y - NODE_H / 2 + 8} width={3} height={NODE_H - 16} rx={1.5} />}
      {lamp && <circle className="n-lamp" cx={x0 + n.w - 7} cy={y - NODE_H / 2 + 7} r={2.5} />}
      <foreignObject x={x0} y={y - NODE_H / 2} width={n.w} height={NODE_H}>
        <div className="n-body">
          <div className="n-text">
            <span className="n-l" title={n.label} data-testid="map-node-label">{nodeLabel(n)}</span>
            <span className="n-s" title={c.sub}>{c.sub}</span>
          </div>
          <span className={cn("n-c", toned && "is-tone")} data-testid="map-node-count" title={c.value === null ? c.missing : undefined}>{text}</span>
        </div>
      </foreignObject>
    </g>
  );
}

function SidePanel({ n, data, events, onClose, onNavigate }: {
  n: MapNode; data: MapData; events: readonly RunEvent[]; onClose: () => void; onNavigate: (l: MapLink) => void;
}) {
  const c = n.count(data);
  const link = n.link(data);
  const lines = events.filter((e) => nodesForEvent(e, data.run).includes(n.id)).slice(-6);
  const href = `${link.to}${link.search && Object.keys(link.search).length ? `?${new URLSearchParams(link.search).toString()}` : ""}`;
  const tone = c.fail ? "fail" : n.tone;
  return (
    <aside aria-label={`${n.label} details`} data-testid="map-side" className="pos-panel flex min-h-0 flex-col overflow-auto">
      <header className="flex items-start gap-2 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <p className="label-wide text-[11px] text-dim">{n.kind}</p>
          <h2 className="wide text-lg font-semibold text-ink">{n.label}</h2>
        </div>
        <button type="button" onClick={onClose} aria-label="Close details" data-testid="map-side-close" className="ml-auto rounded p-1 text-dim hover:text-ink">
          <X className="size-4" aria-hidden />
        </button>
      </header>
      <div className="space-y-4 px-4 py-4 text-sm">
        <p className="flex items-baseline gap-2">
          <span className="display-num text-3xl" style={{ color: tone === "neutral" || tone === "quiet" ? "var(--ink)" : toneVar(tone) }}
            title={c.value === null ? c.missing : undefined} data-testid="map-side-count">{countText(c)}</span>
          <span className="text-dim">{c.sub}</span>
        </p>
        {c.value === null && c.missing && <p className="rounded-md border border-line bg-card px-3 py-2 text-xs text-dim">No count: {c.missing}</p>}
        <p className="text-ink">{n.what}</p>
        <div>
          <h3 className="label-wide mb-1 text-[11px] text-dim">In code</h3>
          <p className="font-mono text-xs text-dim">{n.code}</p>
        </div>
        <div>
          <h3 className="label-wide mb-1 text-[11px] text-dim">Last run</h3>
          {lines.length ? (
            <ol className="space-y-1 font-mono text-xs [overflow-wrap:anywhere]">
              {lines.map((e) => (
                <li key={e.id} className={cn("text-dim", e.level === "error" && "text-fail", e.level === "warn" && "text-amber")}>
                  <span className="text-dim">{clock(e.ts)}</span> {e.message}
                </li>
              ))}
            </ol>
          ) : <p className="text-xs text-dim">The last run wrote no log line for this node.</p>}
        </div>
        <a href={href} data-testid="map-side-link" onClick={(e) => { e.preventDefault(); onNavigate(link); }}
          className="inline-flex h-9 items-center gap-2 rounded-md border border-line-strong bg-card-2 px-3 text-sm font-medium text-ink hover:border-selected">
          {link.label} →
        </a>
      </div>
    </aside>
  );
}

function MapConsole({ lines, cursor, mode, runId, consoleRef, onPick }: {
  lines: readonly TimedEvent[]; cursor: number; mode: ReplayMode; runId: string | null;
  consoleRef: React.RefObject<HTMLOListElement | null>; onPick: (i: number) => void;
}) {
  const live = mode === "live";
  const estimated = lines.some((l) => l.estimated);
  return (
    <section aria-label="Run console" className="pos-panel flex min-h-0 flex-col" data-testid="map-console">
      <header className="flex items-center gap-3 border-b border-line px-4 py-2 text-xs text-dim">
        <h2 className="label-wide text-ink">Console</h2>
        <span className="num">{runId ?? "no run"}</span>
        <span>{lines.length} events{estimated ? " · est. = rebuilt from the run record" : ""}</span>
        <span className="ml-auto">Click a line to jump there</span>
      </header>
      <ol ref={consoleRef} className="max-h-44 overflow-auto px-2 py-1.5 font-mono text-xs leading-5">
        {lines.length === 0 && <li className="px-2 py-2 text-dim">No run to show.</li>}
        {lines.map((s, i) => {
          const pending = !live && i > cursor;
          const cur = i === cursor && !live;
          return (
            <li key={s.event.id} data-testid="map-console-line" aria-current={cur ? "step" : undefined}
              onClick={() => onPick(i)}
              className={cn("flex cursor-pointer gap-3 rounded px-2", cur && "bg-card-2 text-ink", pending && "opacity-35",
                s.event.level === "error" ? "text-fail" : s.event.level === "warn" ? "text-amber" : !cur && "text-dim")}>
              <span className="text-dim">{clock(s.t)}</span>
              <span className="w-12 shrink-0 text-ink/80">{s.event.step}</span>
              <span className="min-w-0 truncate">{s.event.message}</span>
              {s.estimated && <span className="ml-auto shrink-0 text-amber">est.</span>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
