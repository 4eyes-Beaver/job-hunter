import { Link } from "@tanstack/react-router";
import { AlertTriangle, ArrowRight, CalendarClock, Check, CircleX, Clock, ExternalLink, Mail, Plus, Undo2 } from "lucide-react";
import { useEffect, useState } from "react";
import { errorText } from "@/api/client";
import { jobId } from "@/api/keys";
import {
  useAnalytics, useFacets, useIntegrity, useJobs, useLiveRun, useMeta, useRunEvents, useRunHealth, useRuns, useScoring, useSetFollowUp,
} from "@/api/queries";
import type { JobRow, Status, TrackerRow } from "@/api/types";
import { PageHeader } from "@/components/AppShell";
import { ErrorState } from "@/components/ErrorState";
import { IntegrityAlert } from "@/components/IntegrityAlert";
import { TierChip } from "@/components/job/StatusPill";
import { Button } from "@/components/ui/button";
import { LampPanel } from "@/components/ui/panel";
import { DECIDE_KEYS, followLists, statusSegments, unblockItems, type UnblockItem } from "@/domain/dashboard";
import { needsAttention } from "@/domain/health";
import { impactTiles, nextFollowUp } from "@/domain/impact";
import { duration, timeline, unscoredCount } from "@/domain/runs";
import { TIER_LOOK, TIERS } from "@/domain/tier";
import { TONE_FILL } from "@/domain/tone";
import { isTypingTarget } from "@/domain/triage";
import { whyLine } from "@/domain/why";
import { cn } from "@/lib/cn";
import { notify } from "@/lib/notices";
import { useDecisions } from "./register/useDecisions";
import { runLook } from "./RunsPage";

const RUN_TEXT = { ok: "text-ok", fail: "text-fail", live: "text-selected", quiet: "text-dim" } as const;

const today = () => new Date().toLocaleDateString("en-AU", { weekday: "long", day: "numeric", month: "long", year: "numeric" });

export function DashboardPage() {
  const facets = useFacets();
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Today" sub={today()}>
        <Link to="/runs" search={{ new: "run" }} data-testid="dash-new-run"
          className="inline-flex h-9 items-center gap-1.5 rounded-[7px] border border-line-strong px-3 text-sm font-medium text-ink hover:bg-card-2">
          <Plus className="size-4" aria-hidden /> New run
        </Link>
      </PageHeader>
      <div className="min-h-0 flex-1 space-y-6 overflow-auto p-6">
        <IntegrityAlert />
        {facets.isError && <ErrorState error={facets.error} retry={() => void facets.refetch()} title="Could not load counts" />}
        <section aria-label="Today" data-testid="today" className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <DecidePanel />
          <UnblockPanel />
          <FollowPanel className="xl:col-span-2" />
        </section>
        <PipelineHealth />
      </div>
    </div>
  );
}


function DecidePanel() {
  const facets = useFacets();
  const meta = useMeta();
  const jobs = useJobs({ status: ["Pending Review"], sort: "tier", order: "desc", limit: 5, offset: 0 });
  const { decide, undo, canUndo } = useDecisions();
  const rows = jobs.data?.rows ?? [];
  const [cur, setCur] = useState(0);
  const at = Math.min(cur, Math.max(0, rows.length - 1));
  const w = facets.data?.work_queue;
  const review = facets.data?.tier_by_status?.["Pending Review"];
  const threshold = meta.data?.jev.threshold;

  const act = (row: JobRow | undefined, status: Status) => {
    if (!row) return;
    void decide([{ base_url: row.base_url, ref_id: row.ref_id }], status, "none");
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isTypingTarget(e.target) || e.ctrlKey || e.metaKey || e.altKey || document.querySelector("[role=dialog]")) return;
      const k = e.key.toLowerCase();
      if (k === "j" || k === "k") {
        e.preventDefault();
        setCur((c) => Math.max(0, Math.min(rows.length - 1, c + (k === "j" ? 1 : -1))));
      } else if (k === "u" && canUndo) {
        e.preventDefault();
        void undo();
      } else {
        const status = DECIDE_KEYS[k];
        if (status && rows[at]) {
          e.preventDefault();
          act(rows[at], status);
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const total = w?.decide;
  return (
    <LampPanel tone="selected" title="Decide" titleId="h-decide" priority live={Boolean(total)} testId="today-decide"
      state={w ? (
        <div className="grid gap-0.5">
          <p className="text-[15px] font-semibold text-ink">{w.decide} {w.decide === 1 ? "job" : "jobs"} in Pending review</p>
          <p>{w.decide_borderline > 0 && <span className="text-amber">{w.decide_borderline} borderline</span>}
            {w.decide_borderline > 0 ? ` (near the ${threshold ?? "–"} threshold). ` : ""}Start with Top match.</p>
        </div>
      ) : "Loading…"}
      big={<span className="text-[46px] leading-[44px] text-ink">{total ?? "–"}</span>}
      foot={<>
        <Link to="/register" search={{ view: "all", status: "Pending Review", sort: "tier" }} data-testid="today-line-decide-review"
          className="inline-flex items-center gap-1.5 font-semibold text-selected">Open the work queue ({total ?? "–"}) <ArrowRight className="size-3.5" aria-hidden /></Link>
        {canUndo && (
          <Button size="sm" variant="ghost" onClick={() => void undo()} data-testid="dash-undo"><Undo2 className="size-3.5" aria-hidden /> Undo <kbd className="font-mono text-[11px]">U</kbd></Button>
        )}
        <span className="ml-auto hidden items-center gap-3 lg:flex" aria-hidden>
          <span><Key>J</Key><Key>K</Key> move</span><span><Key>A</Key><Key>W</Key><Key>P</Key><Key>S</Key> decide</span><span><Key>U</Key> undo</span>
        </span>
      </>}>
      <div className="px-5 pt-3.5 pb-1.5" role="group" aria-label="Pending review by tier" data-testid="review-tiers">
        <div className="flex h-2 gap-[3px] overflow-hidden rounded" aria-hidden>
          {review && TIERS.filter((t) => (review[t] ?? 0) > 0).map((t) => (
            <i key={t} className={cn("block", TONE_FILL[TIER_LOOK[t].tone])} style={{ flex: review[t] ?? 0 }} />
          ))}
          {!review && <i className="block flex-1 bg-line" />}
        </div>
        <ul className="mt-2.5 flex flex-wrap gap-1.5">
          {TIERS.map((t) => {
            const n = review?.[t] ?? 0;
            return (
              <li key={t}>
                <Link to="/register" search={{ view: "queue", tier: t }} data-testid={`review-tier-${t}`}
                  className={cn("inline-flex h-[30px] items-center gap-2 rounded-[7px] border border-line-strong px-2.5 text-[13px] text-ink hover:border-dim hover:bg-card-2",
                    !n && "border-dashed text-dim")}>
                  <i aria-hidden className={cn("size-2 rounded-[2px]", TONE_FILL[TIER_LOOK[t].tone])} />
                  {TIER_LOOK[t].label} <b className="num font-medium">{review ? n : "–"}</b>
                </Link>
              </li>
            );
          })}
        </ul>
      </div>
      {jobs.isError && <p className="px-5 py-3 text-sm text-fail">Could not load the queue: {errorText(jobs.error)}</p>}
      {jobs.data && rows.length === 0 && (
        <p className="px-5 py-5 text-sm text-dim" data-testid="dash-decide-empty"><Check className="mr-1.5 inline size-4 text-ok" aria-hidden />Nothing to decide. JEV kept no new jobs for you.</p>
      )}
      <ol className="px-2.5 pt-2 pb-1" aria-label="Next jobs to decide">
        {rows.map((r, i) => (
          <QueueRow key={jobId(r)} r={r} on={i === at} onFocus={() => setCur(i)} onAct={(s) => act(r, s)} />
        ))}
      </ol>
    </LampPanel>
  );
}

const Key = ({ children }: { children: string }) => (
  <kbd className="mx-px rounded border border-current/40 px-1 font-mono text-[11px] opacity-80">{children}</kbd>
);

function QueueRow({ r, on, onFocus, onAct }: { r: JobRow; on: boolean; onFocus: () => void; onAct: (s: Status) => void }) {
  const borderline = r.flags.some((f) => f.flag === "near_threshold");
  const why = whyLine({ reason: r.jev_reason, fsRoster: r.is_financial_services });
  return (
    <li data-testid="dash-queue-row" data-current={on || undefined} onFocus={onFocus} onMouseEnter={onFocus}
      className={cn("grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-x-4 gap-y-2 rounded-lg px-2.5 py-2.5 xl:grid-cols-[minmax(0,1fr)_auto_auto_auto]",
        on ? "bg-card-2 shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--selected)_45%,var(--line))]" : "hover:bg-card-2/60")}>
      <div className="min-w-0">
        <p className="flex min-w-0 items-center gap-2 text-[14.5px] font-semibold text-ink">
          <Link to="/register" search={{ view: "all", status: "Pending Review", job: jobId(r) }} className="truncate hover:underline">{r.title}</Link>
          {borderline && (
            <span className="inline-flex h-[22px] shrink-0 items-center gap-1 rounded-md border border-amber/50 bg-amber/10 px-2 text-xs font-medium text-amber">
              <AlertTriangle className="size-3" aria-hidden />Borderline
            </span>
          )}
        </p>
        <p className="mt-0.5 truncate text-[12.5px] text-dim">{r.company} · {r.cluster}{why ? ` · ${why}` : ""}</p>
      </div>
      <div className="text-right">
        <p className="display-num text-lg leading-5 text-ink">{r.anzsco_score ?? "–"}</p>
        <p className="label-wide text-[11px] text-dim">ANZSCO</p>
      </div>
      <TierChip anzsco={r.anzsco_score} fit={r.fit_score} />
      <div role="group" aria-label={`Decide on ${r.title}`} className="col-span-3 flex flex-wrap gap-1.5 xl:col-span-1">
        <Button variant="accept" onClick={() => onAct("Apply")} data-testid="dash-act-apply" title="Apply (A)"><Check className="size-3.5" aria-hidden />Apply{on && <Key>A</Key>}</Button>
        <Button onClick={() => onAct("Watch")} data-testid="dash-act-watch" title="Watch (W)">Watch{on && <Key>W</Key>}</Button>
        <Button onClick={() => onAct("Passed")} data-testid="dash-act-pass" title="Passed: you pass on it (P)">Pass{on && <Key>P</Key>}</Button>
        <Button onClick={() => onAct("Skip")} data-testid="dash-act-skip" title="Skip (S)">Skip{on && <Key>S</Key>}</Button>
      </div>
    </li>
  );
}


function UnblockPanel() {
  const facets = useFacets();
  const live = useLiveRun();
  const runs = useRuns(Boolean(live.data));
  const scoring = useScoring();
  const integrity = useIntegrity();
  const health = useRunHealth();
  const last = live.data ?? runs.data?.[0];
  const items = unblockItems({
    lastRun: last ? { run_id: last.run_id, state: last.state, error: last.error, failed_step: last.failed_step } : null,
    failedChecks: (health.data?.checks ?? []).filter((c) => c.severity === "fail"),
    scorerProblems: scoring.data && !scoring.data.preflight.ok ? scoring.data.preflight.problems : null,
    dbProblems: needsAttention(integrity.data?.checks ?? []).length,
    unscored: facets.data?.work_queue?.triage ?? 0,
  });
  const broken = items.filter((i) => i.tone === "fail").length;
  const waits = items.length - broken;
  const tone = broken ? "fail" : waits ? "amber" : "ok";
  return (
    <LampPanel tone={tone} title="Unblock" titleId="h-unblock" priority testId="today-unblock"
      state={items.length ? [broken && `${broken} broken`, waits && `${waits} ${waits === 1 ? "waits" : "wait"}`].filter(Boolean).join(" · ") : "Nothing is broken"}
      big={<span className="text-2xl" style={{ color: `var(--${tone})` }}>{items.length}</span>}>
      {items.length === 0 ? (
        <p className="px-5 py-5 text-sm text-dim" data-empty="true"><Check className="mr-1.5 inline size-4 text-ok" aria-hidden />The last run, the scorer and the database are fine.</p>
      ) : (
        <ul className="py-1.5">{items.map((u) => <UnblockRow key={u.id} u={u} />)}</ul>
      )}
    </LampPanel>
  );
}

function UnblockRow({ u }: { u: UnblockItem }) {
  const Icon = u.tone === "fail" ? CircleX : AlertTriangle;
  return (
    <li className="grid grid-cols-[20px_minmax(0,1fr)] gap-x-3 gap-y-1 px-[18px] py-3 [&+&]:border-t [&+&]:border-line">
      <Icon className={cn("mt-0.5 size-4", u.tone === "fail" ? "text-fail" : "text-amber")} aria-hidden />
      <div className="min-w-0">
        <p className="font-semibold text-ink">{u.title}</p>
        <p className="mt-0.5 line-clamp-3 text-[12.5px] leading-[18px] text-dim">{u.text}</p>
      </div>
      <Link to={u.link.to} search={u.link.search ?? {}} data-testid={`today-line-${u.id}`}
        className={cn("col-start-2 mt-1.5 inline-flex h-[30px] items-center gap-1.5 justify-self-start rounded-[7px] border px-2.5 text-[13px] font-medium hover:border-current",
          u.tone === "fail" ? "border-fail/60 text-fail" : "border-amber/60 text-amber")}>
        {u.action} <ArrowRight className="size-3.5" aria-hidden />
      </Link>
    </li>
  );
}


function FollowPanel({ className }: { className?: string }) {
  const all = useAnalytics(null);
  const facets = useFacets();
  const w = facets.data?.work_queue;
  const { due, interviews } = followLists(all.data?.tracker ?? []);
  const n = (w?.follow_up ?? due.length) + (w?.interview ?? interviews.length);
  return (
    <LampPanel tone="amber" title="Follow up" titleId="h-follow" priority className={className} testId="today-follow_up"
      state={`${w?.follow_up ?? due.length} due · ${w?.interview ?? interviews.length} ${(w?.interview ?? interviews.length) === 1 ? "interview" : "interviews"}`}
      big={<span className="text-2xl text-amber">{all.data || w ? n : "–"}</span>}>
      <div className="grid grid-cols-1 lg:grid-cols-2">
        <div className="pb-2">
          <p className="flex items-center gap-2.5 px-[18px] pt-3 pb-1.5 font-semibold text-ink">
            <Clock className="size-4 text-amber" aria-hidden />
            <span><b className="num">{w?.follow_up ?? due.length}</b> applications with no reply after {w?.follow_up_after_days ?? 14}+ days</span>
          </p>
          <ul>
            {due.slice(0, 4).map((t) => <FollowRow key={`${t.base_url}${t.ref_id}`} t={t} />)}
            {all.data && due.length === 0 && <li className="py-2 pr-[18px] pl-11 text-sm text-dim">None due.</li>}
          </ul>
          {due.length > 4 && (
            <p className="pt-1 pl-11"><Link to="/register" search={{ view: "all", status: "Applied", sort: "applied_at", order: "asc" }} data-testid="today-line-follow-applied"
              className="inline-flex items-center gap-1.5 text-[12.5px] text-selected">Show all {due.length} <ArrowRight className="size-3.5" aria-hidden /></Link></p>
          )}
        </div>
        <div className="pb-2 lg:border-l lg:border-line">
          <p className="flex items-center gap-2.5 px-[18px] pt-3 pb-1.5 font-semibold text-ink">
            <CalendarClock className="size-4 text-gold" aria-hidden />
            <span><b className="num">{w?.interview ?? interviews.length}</b> interviews to prepare</span>
          </p>
          <ul>
            {interviews.slice(0, 4).map((t) => (
              <li key={`${t.base_url}${t.ref_id}`} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 py-[7px] pr-[18px] pl-11 [&+&]:border-t [&+&]:border-dashed [&+&]:border-line">
                <div className="min-w-0">
                  <p className="truncate text-[13.5px] text-ink">{t.title}</p>
                  <p className="truncate text-xs text-dim">{t.company}{t.days_open !== null ? ` · open ${t.days_open} d` : ""}</p>
                </div>
                <a href={t.link} target="_blank" rel="noreferrer" data-testid="dash-open-ad" aria-label={`Open the ad for ${t.title}`}
                  className="inline-flex h-[26px] items-center gap-1 rounded-[7px] border border-line-strong px-2 text-xs text-ink hover:bg-card-2">
                  Open ad <ExternalLink className="size-3" aria-hidden />
                </a>
              </li>
            ))}
            {all.data && interviews.length === 0 && <li className="py-2 pr-[18px] pl-11 text-sm text-dim">No interviews yet.</li>}
          </ul>
        </div>
      </div>
    </LampPanel>
  );
}

function FollowRow({ t }: { t: TrackerRow }) {
  const save = useSetFollowUp();
  const log = () => {
    const next = nextFollowUp(new Date());
    save.mutate({ base_url: t.base_url, ref_id: t.ref_id, follow_up_on: next, note: t.follow_up_note ?? "", followed_up: true }, {
      onSuccess: () => notify({ tone: "info", text: `Follow-up recorded for ${t.title}. Next one ${next}.` }),
      onError: (e) => notify({ tone: "error", text: errorText(e) }),
    });
  };
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-x-4 py-[7px] pr-[18px] pl-11 [&+&]:border-t [&+&]:border-dashed [&+&]:border-line">
      <div className="min-w-0">
        <p className="truncate text-[13.5px] text-ink">{t.title}</p>
        <p className="truncate text-xs text-dim">{t.company} · {t.cluster}</p>
      </div>
      <span className="num text-[12.5px] text-dim">{t.days_open ?? "–"} d</span>
      <Button size="sm" onClick={log} disabled={save.isPending} data-testid="dash-log-follow-up" aria-label={`Log a follow-up for ${t.title}`}>
        <Mail className="size-3.5" aria-hidden /> Log follow-up
      </Button>
    </li>
  );
}


function Kpi({ label, value, sub, to, search, tone }: {
  label: string; value: number | undefined; sub: string; to: "/register" | "/analytics"; search?: Record<string, string>; tone?: "warn";
}) {
  return (
    <Link to={to} search={search ?? {}} data-testid="kpi" className="group rounded-lg border border-line bg-panel px-3.5 py-3 hover:border-line-strong">
      <p className="text-xs text-dim">{label}</p>
      <p className={cn("display-num mt-1 text-xl", tone === "warn" && value ? "text-amber" : "text-ink/80")}>{value ?? "–"}</p>
      <p className="mt-0.5 truncate text-xs text-dim group-hover:text-dim">{sub}</p>
    </Link>
  );
}

function PipelineHealth() {
  const facets = useFacets();
  const week = useAnalytics(7);
  const all = useAnalytics(null);
  const meta = useMeta();
  const live = useLiveRun();
  const runs = useRuns(Boolean(live.data));
  const scoring = useScoring();
  const last = live.data ?? runs.data?.[0];
  const events = useRunEvents(last?.run_id ?? null, Boolean(live.data));
  const steps = timeline(events.data?.events ?? []).filter((s) => ["scrape", "pack", "score", "import", "health"].includes(s.step));
  const st = facets.data?.by_status ?? {};
  const sum = (...k: string[]) => (facets.data ? k.reduce((n, x) => n + (st[x] ?? 0), 0) : undefined);
  const due = all.data?.no_reply_due;
  const segs = statusSegments(st);
  const health = runLook(last?.state ?? "queued");
  return (
    <section aria-labelledby="h-health" className="space-y-3 pt-2">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 id="h-health" className="label-wide text-xs text-dim" data-testid="pipeline-heading">Pipeline health</h2>
        <span className="text-xs text-dim">Counts across the register{facets.data ? ` (${facets.data.total} jobs)` : ""}. Nothing here needs you unless it turns red.</span>
        <Link to="/system-map" className="ml-auto inline-flex items-center gap-1.5 text-xs text-selected" data-testid="dash-open-map">
          Open the System map <ArrowRight className="size-3.5" aria-hidden />
        </Link>
      </div>
      <div className="grid grid-cols-3 gap-2.5 xl:grid-cols-6">
        <Kpi label="Work queue" value={sum("New", "Pending Review")} sub="New + Pending review" to="/register" />
        <Kpi label="Shortlist" value={sum("Apply", "Watch")} sub="Apply + Watch" to="/register" search={{ view: "shortlist" }} />
        <Kpi label="Live" value={sum("Applied", "Interview")} sub="Applied + Interview" to="/register" search={{ view: "live" }} />
        <Kpi label="Follow-up due" value={due} sub={`Applied ${meta.data?.no_reply_after_days ?? "–"}+ days, no reply`} to="/analytics" tone="warn" />
        <Kpi label="Accepted by JEV" value={facets.data?.by_decision.accept} sub={`of ${facets.data ? facets.data.total - unscoredCount(facets.data.by_decision) : "–"} scored`} to="/register" search={{ view: "all", decision: "accept" }} />
        <Kpi label="New this week" value={week.data?.total} sub="First seen in the last 7 days" to="/register" search={{ view: "all" }} />
      </div>
      <div className="grid grid-cols-1 gap-2.5 lg:grid-cols-2 xl:grid-cols-4">
        <section aria-label="Last run" className="rounded-lg border border-line bg-panel p-4 xl:col-span-2">
          <h3 className="flex items-center text-xs font-semibold text-dim">Last run
            <Link to="/runs" search={last ? { run: last.run_id } : {}} className="ml-auto font-normal text-selected" data-testid="dash-open-runs">Open runs</Link></h3>
          {last ? (
            <div className="mt-2 text-sm">
              <p className="flex flex-wrap items-center gap-2 text-ink">
                <span className="num">{last.run_id}</span>
                <span className={cn("inline-flex h-[22px] items-center gap-1 rounded-md border px-2 text-xs", RUN_TEXT[health.tone], health.tone === "fail" ? "border-fail/50" : "border-line-strong")}>
                  <span aria-hidden>{health.glyph}</span>{health.text}
                </span>
                {last.health && last.health !== "ok" && (
                  <span className={cn("inline-flex h-[22px] items-center gap-1 rounded-md border px-2 text-xs", last.health === "fail" ? "border-fail/50 text-fail" : "border-amber/50 text-amber")}>
                    {last.health === "fail" ? `${last.checks_fail} checks failed` : `${last.checks_warn} warnings`}
                  </span>
                )}
              </p>
              {steps.length > 0 && (
                <ol className="mt-3 grid grid-cols-5 gap-2" aria-label="Steps">
                  {steps.map((s) => (
                    <li key={`${s.step}${s.started}`} className="min-w-0">
                      <span aria-hidden className={cn("block h-1 rounded-full", s.level === "error" ? "bg-fail" : s.level === "warn" ? "bg-amber" : "bg-ok/70")} />
                      <p className="mt-1.5 text-xs text-ink">{s.step}</p>
                      <p className="num text-xs text-dim">{duration(s.seconds)}</p>
                    </li>
                  ))}
                </ol>
              )}
              {last.error && <p className="mt-2 text-xs text-dim">{last.error}</p>}
            </div>
          ) : <p className="mt-2 text-sm text-dim">No runs yet.</p>}
        </section>
        <section aria-label="Status counts" className="rounded-lg border border-line bg-panel p-4 xl:col-span-2">
          <h3 className="flex items-center text-xs font-semibold text-dim">Jobs by status
            <Link to="/register" search={{ view: "all" }} className="ml-auto font-normal text-selected" data-testid="dash-open-register">Open register</Link></h3>
          <div className="mt-3 flex h-2 gap-[2px] overflow-hidden rounded" aria-hidden>
            {segs.map((s) => <i key={s.status} title={`${s.label} ${s.count}`} className={cn("block", TONE_FILL[s.tone])} style={{ flex: s.count }} />)}
          </div>
          <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-dim" aria-label={`Jobs by status, ${facets.data?.total ?? "–"} in all`}>
            {segs.map((s) => (
              <li key={s.status}>
                <Link to="/register" search={{ view: "all", status: s.status }} className="inline-flex items-center gap-1.5 hover:text-ink">
                  <i aria-hidden className={cn("size-2 rounded-[2px]", TONE_FILL[s.tone])} />{s.label} <b className="num font-medium text-ink">{s.count}</b>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section aria-label="Match tiers" data-testid="tier-counts" className="rounded-lg border border-line bg-panel p-4 lg:col-span-2 xl:col-span-3">
          <h3 className="text-xs font-semibold text-dim">Match tiers <span className="font-normal text-dim">· all jobs, by ANZSCO 224712 score and fit</span></h3>
          <div className="mt-2 grid grid-cols-4 gap-2">
            {TIERS.map((t) => (
              <Link key={t} to="/register" search={{ view: "all", tier: t }} data-testid={`dash-tier-${t}`}
                className="rounded-md border border-line px-3 py-2 hover:border-line-strong" title={TIER_LOOK[t].rule}>
                <p className="text-xs text-ink"><span aria-hidden className={cn("mr-1.5 inline-block size-2 rounded-[2px]", TONE_FILL[TIER_LOOK[t].tone])} />{TIER_LOOK[t].label}</p>
                <p className="display-num mt-1 text-base text-ink/80">{facets.data?.by_tier[t] ?? "–"}</p>
                <p className="mt-0.5 truncate text-xs text-dim">{TIER_LOOK[t].rule}</p>
              </Link>
            ))}
          </div>
        </section>
        <section aria-label="Scorer" className="rounded-lg border border-line bg-panel p-4">
          <h3 className="text-xs font-semibold text-dim">Scorer</h3>
          {scoring.isPending && <p className="mt-2 text-sm text-dim" data-testid="scorer-checking">○ Checking the scorer…</p>}
          {scoring.isError && (
            <div className="mt-2 text-sm" data-testid="scorer-error">
              <p className="text-fail"><span aria-hidden>✕</span> Could not check the scorer: {errorText(scoring.error)}</p>
              <button type="button" data-testid="scorer-retry" onClick={() => void scoring.refetch()} className="mt-1 text-sm text-ink underline underline-offset-2">Retry</button>
            </div>
          )}
          {scoring.data && (
            <div className="mt-2 text-sm">
              <p className={scoring.data.preflight.ok ? "text-ok" : "text-fail"}>
                <span aria-hidden>{scoring.data.preflight.ok ? "✓" : "✕"}</span> {scoring.data.preflight.ok ? "Ready to score" : "Cannot score"}
              </p>
              <p className="mt-1 text-xs text-dim">{scoring.data.preflight.waiting_packs} packs waiting</p>
            </div>
          )}
        </section>
      </div>
      {all.data && (
        <dl className="grid grid-cols-2 gap-2.5 md:grid-cols-5" aria-label="Impact" data-testid="dash-impact">
          {impactTiles(all.data.impact).map((t) => (
            <div key={t.id} className="rounded-lg border border-line bg-panel px-3.5 py-3">
              <dt className="text-xs text-dim">{t.label}</dt>
              <dd className="display-num mt-1 text-lg text-ink/80">{t.value}</dd>
              <dd className="mt-0.5 line-clamp-2 text-xs text-dim">{t.sub}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
