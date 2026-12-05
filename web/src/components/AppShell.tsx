import { Link, Outlet } from "@tanstack/react-router";
import { BarChart3, FlaskConical, Gauge, History, Network, Play, Settings, Table2, type LucideIcon } from "lucide-react";
import { useFacets, useHealth, useLiveRun, useMeta, useRunHealth, UI_API_VERSION } from "@/api/queries";
import { healthSummary, runHealthLook } from "@/domain/health";
import { NAV, type NavIcon } from "@/domain/nav";
import { TONE_FILL } from "@/domain/tone";
import { CommandPalette, PaletteTrigger } from "./palette/CommandPalette";
import { Notices } from "./Notices";
import { cn } from "@/lib/cn";

const ICON: Record<NavIcon, LucideIcon> = {
  dashboard: Gauge, register: Table2, runs: Play, scoring: FlaskConical, history: History,
  map: Network, analytics: BarChart3, settings: Settings,
};

function HealthDot() {
  const h = useHealth();
  const meta = useMeta();
  const ok = h.isSuccess;
  const label = h.isPending ? "Checking API" : ok ? "API connected" : "API not reachable";
  return (
    <Link to="/settings" className="flex items-center gap-2 rounded px-2 py-1 text-xs text-dim hover:text-ink" data-testid="health-dot">
      <span
        aria-hidden
        className={cn("size-2 rounded-full", h.isPending ? "bg-mute" : ok ? "bg-ok" : "bg-fail")}
      />
      <span>{label}</span>
      {ok && meta.data && <span className="num ml-auto">v{meta.data.api_version}</span>}
    </Link>
  );
}

function RunHealthDot() {
  const h = useRunHealth();
  const data = h.data;
  if (!data?.run_id) return null;
  const look = runHealthLook({ health: data.health, checks: data.checks });
  return (
    <Link to="/runs" className="flex items-center gap-2 rounded px-2 py-1 text-xs text-dim hover:text-ink"
      data-testid="run-health-dot" data-health={data.health ?? "none"} data-look={look.text}
      aria-label={`Last run: ${look.text}. ${healthSummary(data.checks)}`} title={healthSummary(data.checks)}>
      <span aria-hidden className={cn("size-2 rounded-full", TONE_FILL[look.tone])} />
      <span>Last run: {look.text.toLowerCase()}</span>
    </Link>
  );
}

export function LivePill() {
  const live = useLiveRun();
  const run = live.data;
  if (!run) return null;
  const stale = live.isError;
  const sc = run.scoring;
  const scoring = sc?.total ? ` · scoring ${Math.round(((sc.scored ?? 0) / sc.total) * 100)}%` : "";
  return (
    <Link
      to="/runs"
      data-testid="live-run-pill"
      data-stale={stale || undefined}
      className={cn(
        "flex items-center gap-2 rounded-full border px-3 py-1 text-xs text-ink",
        stale ? "border-line" : "live-pulse border-selected/70",
      )}
    >
      <span className={cn("size-1.5 rounded-full", stale ? "bg-dim" : "bg-selected")} aria-hidden />
      <span className="num">{run.run_id}</span>
      <span className="text-dim">{stale ? `last seen ${run.state} · API not reachable` : `${run.state}${scoring}`}</span>
    </Link>
  );
}

function VersionBanner() {
  const meta = useMeta();
  if (!meta.data || meta.data.api_version >= UI_API_VERSION) return null;
  return (
    <div role="alert" className="border-b border-amber/50 bg-amber/10 px-4 py-2 text-sm text-ink">
      This UI expects job_hunter API version {UI_API_VERSION}, but the API reports version {meta.data.api_version}.
      Update job_hunter before you use bulk actions or runs.
    </div>
  );
}

export function AppShell() {
  const facets = useFacets();
  const decide = facets.data?.work_queue?.decide ?? 0;
  return (
    <div className="grid h-full grid-cols-[232px_minmax(0,1fr)]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-card focus:p-2">Skip to content</a>
      <nav aria-label="Main" className="flex flex-col border-r border-line bg-rail">
        <div className="flex items-center gap-2.5 px-4 pt-4 pb-5">
          <svg viewBox="0 0 28 28" className="size-7 shrink-0" aria-hidden>
            <rect x="0.5" y="0.5" width="27" height="27" rx="7" fill="var(--card-2)" stroke="var(--line-strong)" />
            <path d="M7 9h14M7 14h9M7 19h5" stroke="var(--selected)" strokeWidth="2.2" strokeLinecap="round" />
            <circle cx="20" cy="19" r="2.2" fill="var(--ok)" />
          </svg>
          <div className="min-w-0">
            <p className="wide text-sm font-semibold text-ink">Job Ops</p>
            <p className="truncate text-xs text-dim">ANZSCO 224712 · Sydney</p>
          </div>
        </div>
        <div className="flex-1 overflow-auto px-2.5">
          {NAV.map((g) => (
            <div key={g.group} className="mb-4">
              <p className="label-wide px-2.5 pb-1.5 text-[11px] text-dim">{g.group}</p>
              {g.items.map((it) => {
                const Icon = ICON[it.icon];
                return (
                  <Link
                    key={it.to}
                    to={it.to}
                    activeOptions={{ exact: it.to === "/" }}
                    data-testid={it.to === "/system-map" ? "nav-system-map" : undefined}
                    className="group relative flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm text-dim hover:bg-card hover:text-ink data-[status=active]:bg-card-2 data-[status=active]:text-ink"
                  >
                    <span aria-hidden className="absolute top-2 bottom-2 left-0 w-[3px] rounded-full bg-selected opacity-0 group-data-[status=active]:opacity-100" />
                    <Icon className="size-4 group-data-[status=active]:text-selected" aria-hidden />
                    <span className="flex-1">{it.label}</span>
                    {it.to === "/register" && facets.data && <span className="num text-xs text-dim">{facets.data.total}</span>}
                    {it.to === "/" && decide > 0 && (
                      <span className="inline-flex items-center gap-1 text-xs text-amber" data-testid="nav-decide"
                        aria-label={`${decide} jobs to decide`} title="Jobs in Pending Review: decide them">
                        <span aria-hidden className="size-1.5 rounded-full bg-amber" />
                        <span className="num">{decide}</span>
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          ))}
        </div>
        <div className="border-t border-line p-2.5">
          <RunHealthDot />
          <HealthDot />
        </div>
      </nav>
      <div className="flex min-h-0 min-w-0 flex-col">
        <VersionBanner />
        <main id="main" className="min-h-0 flex-1 overflow-hidden">
          <Outlet />
        </main>
      </div>
      <CommandPalette />
      <Notices />
    </div>
  );
}

export function PageHeader({ title, sub, children }: { title: string; sub?: string; children?: React.ReactNode }) {
  return (
    <header className="flex min-h-16 items-center gap-4 border-b border-line px-6 py-3">
      <div className="min-w-0">
        <h1 className="wide text-xl leading-6 font-semibold text-ink">{title}</h1>
        {sub && <p className="mt-0.5 truncate text-xs text-dim">{sub}</p>}
      </div>
      <div className="ml-auto flex items-center gap-2">
        <LivePill />
        <PaletteTrigger />
        {children}
      </div>
    </header>
  );
}
