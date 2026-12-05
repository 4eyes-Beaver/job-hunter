import { Plus, X } from "lucide-react";
import { Dialog as D } from "radix-ui";
import { useEffect, useState } from "react";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { errorText, isApiDown } from "@/api/client";
import { checksPending, useFullRunLog, useLiveRun, usePackPreview, useResumeRun, useRunChecks, useRunEvents, useRunLog, useRuns, useStartRun } from "@/api/queries";
import { apiBase } from "@/api/client";
import { ScoreOnlyForm } from "@/components/ScoreOnlyForm";
import { UrlIntakeForm } from "@/components/UrlIntakeForm";
import { duration, isScoreOnly, parseRunsSearch, resultLine, runStatuses, SCORE_ONLY_DEFAULT, scoreOnlyBody, statusRows, timeline } from "@/domain/runs";
import { CheckList, HealthBadge } from "@/components/health";
import { needsAttention, runHealthSummary } from "@/domain/health";
import { useMeta } from "@/api/queries";
import type { Run, RunState } from "@/api/types";
import { ErrorState } from "@/components/ErrorState";
import { PageHeader } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/cn";

const STEPS: ReadonlyArray<{ state: RunState; label: string }> = [
  { state: "scraping", label: "Scrape cards" },
  { state: "exporting", label: "Pack for scoring" },
  { state: "scoring", label: "JEV scoring" },
  { state: "done", label: "Done" },
];

const when = (iso: string | null) => (iso ? new Date(iso).toLocaleString("en-AU", { dateStyle: "medium", timeStyle: "short" }) : "–");

function stepIndex(run: Run): number {
  if (run.state === "failed") {
    const i = STEPS.findIndex((s) => s.state === run.failed_step);
    return i >= 0 ? i : 0;
  }
  if (run.state === "queued") return -1;
  return STEPS.findIndex((s) => s.state === run.state);
}

export function runLook(state: RunState): { text: string; glyph: string; tone: "ok" | "fail" | "live" | "quiet" } {
  switch (state) {
    case "queued": return { text: "Queued", glyph: "○", tone: "quiet" };
    case "scraping": return { text: "Scraping", glyph: "◐", tone: "live" };
    case "exporting": return { text: "Packing", glyph: "◐", tone: "live" };
    case "scoring": return { text: "Scoring", glyph: "◐", tone: "live" };
    case "done": return { text: "Done", glyph: "✓", tone: "ok" };
    case "failed": return { text: "Failed", glyph: "✕", tone: "fail" };
  }
}

function Ladder({ run }: { run: Run }) {
  const at = stepIndex(run);
  const scoreOnly = isScoreOnly(run);
  return (
    <ol className="flex items-center gap-2" aria-label="Run steps" data-testid="run-ladder">
      {STEPS.map((s, i) => {
        if (scoreOnly && s.state === "scraping")
          return (
            <li key={s.state} className="flex items-center gap-2" data-testid="run-step-skipped">
              <span className="inline-flex items-center gap-1.5 rounded-md border border-dashed border-line px-2.5 py-1 text-sm text-dim">
                <span aria-hidden>–</span>Scrape skipped (score only: {runStatuses(run).join(", ")})
              </span>
              <span className="h-px w-6 bg-line" aria-hidden />
            </li>
          );
        const failedHere = run.state === "failed" && i === at;
        const done = run.state === "done" || i < at;
        const current = i === at && !failedHere && run.state !== "done";
        return (
          <li key={s.state} className="flex items-center gap-2">
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-sm",
                failedHere ? "border-fail text-fail" : current ? "border-selected text-ink" : done ? "border-ok/60 text-ink" : "border-line text-dim",
              )}
              aria-current={current ? "step" : undefined}
            >
              <span aria-hidden>{failedHere ? "✕" : done ? "✓" : current ? "◐" : "○"}</span>
              {s.label}
              {failedHere && <span className="sr-only"> (failed here)</span>}
            </span>
            {i < STEPS.length - 1 && <span className="h-px w-6 bg-line" aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}

const timeOf = (iso: string) => new Date(iso).toLocaleTimeString("en-AU", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const LEVEL_TEXT = { info: "text-ink", warn: "text-amber", error: "text-fail" } as const;
const LEVEL_GLYPH = { info: "●", warn: "▲", error: "✕" } as const;

function RunTimeline({ run, live }: { run: Run; live: boolean }) {
  const q = useRunEvents(run.run_id, live);
  const steps = timeline(q.data?.events ?? []);
  return (
    <section aria-label="Run timeline" data-testid="run-timeline" className="border-t border-line pt-3">
      <h3 className="label-wide mb-2 text-[11px] text-dim">What the run did</h3>
      {q.isError ? <p className="text-sm text-fail">{errorText(q.error)}</p>
        : !steps.length ? <p className="text-sm text-dim" data-testid="run-timeline-empty">{q.isPending ? "Loading…" : "No step events for this run: it ran before the run log existed. The full log below is built from its card and scoring logs."}</p>
        : (
          <ol className="space-y-2">
            {steps.map((st, i) => (
              <li key={`${st.step}-${i}`} data-testid="run-timeline-step" data-step={st.step} data-level={st.level}>
                <p className="flex items-center gap-2 text-sm">
                  <span aria-hidden className={LEVEL_TEXT[st.level]}>{LEVEL_GLYPH[st.level]}</span>
                  <span className="font-medium text-ink">{st.step}</span>
                  <span className="num text-xs text-dim">{timeOf(st.started)} · {duration(st.seconds)}</span>
                </p>
                <ul className="mt-0.5 ml-5 space-y-0.5">
                  {st.events.map((e) => (
                    <li key={e.id} className={cn("text-xs", e.level === "info" ? "text-dim" : LEVEL_TEXT[e.level])}>
                      <span className="num">{timeOf(e.ts)}</span> {e.message}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        )}
    </section>
  );
}

function StatusChange({ run }: { run: Run }) {
  if (!run.status_before || !run.status_after) return null;
  const rows = statusRows(run.status_before, run.status_after);
  return (
    <table className="w-full max-w-md text-sm" aria-label="Jobs by status, before and after" data-testid="run-status-change">
      <thead>
        <tr className="text-left text-xs text-dim">
          <th className="py-1 font-medium">Status</th><th className="text-right font-medium">Before</th><th className="text-right font-medium">After</th><th className="text-right font-medium">Change</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.status} className={cn("border-t border-line", r.status === "Total" && "font-medium")}>
            <td className="py-1 text-ink">{r.status}</td>
            <td className="num text-right text-dim">{r.before}</td>
            <td className="num text-right text-ink">{r.after}</td>
            <td className={cn("num text-right", r.change ? "text-ink" : "text-dim")}>{r.change > 0 ? `+${r.change}` : r.change || "–"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function FullLog({ run }: { run: Run }) {
  const [open, setOpen] = useState(false);
  const q = useFullRunLog(run.run_id, open);
  const href = `${apiBase()}/api/runs/${encodeURIComponent(run.run_id)}/log/full?download=true`;
  return (
    <div data-testid="run-full-log">
      <div className="flex items-center gap-3">
        <button type="button" className="text-xs text-ink underline underline-offset-2" onClick={() => setOpen(!open)} data-testid="run-full-log-toggle">
          {open ? "Hide full log" : "Show full log"}
        </button>
        <a href={href} download={`run_${run.run_id}.log`} className="text-xs text-ink underline underline-offset-2" data-testid="run-full-log-download">Download full log</a>
      </div>
      {open && (
        <pre className="num mt-1 max-h-[32rem] overflow-auto rounded-md bg-bg p-3 text-xs leading-5 text-ink" data-testid="run-full-log-text">
          {q.isPending ? "Loading…" : q.isError ? errorText(q.error) : q.data}
        </pre>
      )}
    </div>
  );
}

function HealthSection({ run, live }: { run: Run; live: boolean }) {
  const q = useRunChecks(run.run_id, live, run.finished_at);
  const [showAll, setShowAll] = useState(false);
  if (live) return null;
  const data = q.data;
  const checks = data?.checks ?? [];
  const shown = showAll ? checks : needsAttention(checks);
  return (
    <section aria-label="Health" data-testid="run-health" data-health={data?.health ?? "none"} className="border-t border-line pt-3">
      <div className="mb-2 flex items-center gap-2">
        <h3 className="label-wide text-[11px] text-dim">Health</h3>
        <HealthBadge health={data?.health} state={run.state} checks={data?.checks} testid="run-health-badge" />
        <span className="text-sm text-dim" data-testid="run-health-summary">
          {q.isPending ? "Loading checks…" : q.isError ? errorText(q.error) : data?.health || run.state === "failed" ? runHealthSummary(run.state, checks)
            : checksPending(run.finished_at, q.dataUpdatedAt) ? "The checks run a moment after the run ends."
            : "No checks for this run. It ran before the checks existed, or the checks did not run."}
        </span>
        {checks.length > 0 && (
          <button type="button" className="ml-auto text-xs text-dim underline-offset-2 hover:underline" onClick={() => setShowAll(!showAll)} data-testid="run-health-all">
            {showAll ? "Show problems only" : `Show all ${checks.length} checks`}
          </button>
        )}
      </div>
      {shown.length > 0 && <CheckList checks={shown} runId={run.run_id} />}
    </section>
  );
}

function RunPanel({ run, live, stale }: { run: Run; live: boolean; stale: boolean }) {
  const [source, setSource] = useState("main");
  const log = useRunLog(run.run_id, source, live);
  const resume = useResumeRun();
  const look = runLook(run.state);
  const streams = Object.entries(run.streams);
  const sc = run.scoring;
  return (
    <section className="pos-panel overflow-hidden" aria-label={`Run ${run.run_id}`} data-testid="run-panel">
      <header className="tone-head flex flex-wrap items-center gap-3 px-4 py-3"
        style={{ "--tone": look.tone === "fail" ? "var(--fail)" : look.tone === "ok" ? "var(--ok)" : look.tone === "live" ? "var(--selected)" : "var(--dim)" }}>
        <span className={cn("lamp", look.tone === "live" && !stale && "lamp-live")} aria-hidden />
        <h2 className="display-num text-base font-semibold text-ink">{run.run_id}</h2>
        <span
          data-testid="run-state"
          className={cn(
            "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs",
            look.tone === "fail" ? "border-fail/60 text-fail" : look.tone === "ok" ? "border-ok/60 text-ok" : look.tone === "live" ? (stale ? "border-line text-dim" : "live-pulse border-selected text-ink") : "border-line text-dim",
          )}
        >
          <span aria-hidden>{look.glyph}</span> {look.text}{stale && look.tone === "live" ? " (last seen)" : ""}
        </span>
        <span className="text-xs text-dim">started {when(run.started_at)}{run.finished_at ? ` · finished ${when(run.finished_at)}` : ""}</span>
        {run.state === "failed" && (
          <Button size="sm" variant="primary" className="ml-auto" disabled={resume.isPending || live} onClick={() => resume.mutate(run.run_id)} data-testid="run-resume">
            Resume run
          </Button>
        )}
      </header>
      <div className="space-y-4 p-4">
        <p className="text-base font-medium text-ink" data-testid="run-result" role="status">
          {resultLine({ state: run.state, newJobs: streams.reduce((n, [, st]) => n + st.new_jobs, 0), scored: sc?.scored ?? null,
            scoreTotal: sc?.total ?? null, statusBefore: run.status_before ?? null, statusAfter: run.status_after ?? null })}
        </p>
        <Ladder run={run} />
        {run.error && (
          <div role="alert" className="rounded-md border border-fail/50 bg-fail/5 p-3 text-sm" data-testid="run-error">
            <p className="font-medium text-ink">
              Failed at {run.failed_step ?? "an unknown step"}.
            </p>
            <p className="mt-1 text-dim">{run.error}</p>
            {run.error.startsWith("interrupted:") && (
              <p className="mt-1 text-dim" data-testid="run-interrupted">The run's process stopped before it finished (the API was stopped or restarted, or the machine slept). Nothing is lost: press Resume run to continue from this step.</p>
            )}
            {/key|TYPESAFE|JEV_API/i.test(run.error) && (
              <p className="mt-1 text-dim">The scrape results are saved. Add a scorer key to job_hunter and press Resume run.</p>
            )}
          </div>
        )}
        {resume.isError && <ErrorState error={resume.error} title="Resume failed" />}
        <HealthSection run={run} live={live} />
        {streams.length > 0 && (
          <table className="w-full text-sm" aria-label="Cards">
            <thead>
              <tr className="text-left text-xs text-dim">
                <th className="py-1 font-medium">Card</th><th className="font-medium">State</th><th className="font-medium">Attempt</th>
                <th className="font-medium">Query</th><th className="font-medium">Board</th><th className="text-right font-medium">Found</th><th className="text-right font-medium">Duplicates</th><th className="text-right font-medium">New jobs</th><th className="text-right font-medium">Time</th>
              </tr>
            </thead>
            <tbody>
              {streams.map(([card, st]) => (
                <tr key={card} className="border-t border-line">
                  <td className="py-1.5 text-ink">{card}</td>
                  <td className={cn(st.state === "failed" ? "text-fail" : "text-ink")}>{st.state}</td>
                  <td className="num text-dim">{st.attempts}</td>
                  <td className="num text-dim">{st.progress?.keyword_n ? `${st.progress.keyword_i ?? 0}/${st.progress.keyword_n}` : "–"}</td>
                  <td className="text-dim">{st.progress?.board ?? "–"}</td>
                  <td className="num text-right text-dim">{st.found ?? "–"}</td>
                  <td className="num text-right text-dim">{st.duplicates ?? "–"}</td>
                  <td className="num text-right text-ink">{st.new_jobs}</td>
                  <td className="num text-right text-dim">{st.seconds !== null ? `${st.seconds.toFixed(1)} s` : st.progress?.eta ?? "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="text-sm text-dim">
          Packed <span className="num text-ink">{run.packed_jobs ?? 0}</span> jobs in <span className="num text-ink">{run.packs.length}</span> packs
          {sc?.total ? <> · scored <span className="num text-ink">{sc.scored ?? 0}/{sc.total}</span></> : null}
          {run.promoted_no_reply ? <> · moved <span className="num text-ink">{run.promoted_no_reply}</span> to No reply</> : null}
        </p>
        <StatusChange run={run} />
        <RunTimeline run={run} live={live} />
        <details open={live} data-testid="run-log-section">
          <summary className="cursor-pointer text-xs font-semibold tracking-wide text-dim uppercase" data-testid="run-log-toggle">Log</summary>
          <div className="mt-1 mb-1 flex items-center gap-2">
            <select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Log source" className="bg-card text-xs text-ink" data-testid="log-source">
              <option value="main">Run</option>
              <option value="scoring">Scoring</option>
              {streams.map(([c]) => <option key={c} value={c}>{c}</option>)}
            </select>
            {live && <span className="text-xs text-dim">updates every 2 s</span>}
          </div>
          <pre className="num max-h-64 overflow-auto rounded-md bg-bg p-3 text-xs leading-5 text-ink" data-testid="run-log" aria-live="off">
            {log.isError ? errorText(log.error) : log.data?.lines.length ? log.data.lines.join("\n") : live || log.isPending ? "No log lines yet." : "This log source has no lines. Open the full log below."}
          </pre>
          <FullLog run={run} />
        </details>
      </div>
    </section>
  );
}

export function RunsPage() {
  const meta = useMeta();
  const live = useLiveRun();
  const isLive = Boolean(live.data);
  const runs = useRuns(isLive);
  const start = useStartRun();
  const [picked, setCats] = useState<string[] | null>(null);
  const [limit, setLimit] = useState(50);
  const [parallel, setParallel] = useState(3);
  const [maxQueries, setMaxQueries] = useState(0);
  const search = parseRunsSearch(useSearch({ strict: false }));
  const navigate = useNavigate();
  const [watchPicked, setWatchId] = useState<string | null>(null);
  const watchId = watchPicked ?? search.run;
  const [scoreStatuses, setScoreStatuses] = useState<string[]>([...SCORE_ONLY_DEFAULT]);
  const [scoreMax, setScoreMax] = useState(0);
  const [newRun, setNewRun] = useState(search.new !== null);

  const [seenNew, setSeenNew] = useState<string | null>(search.new);
  if (search.new !== seenNew) {
    setSeenNew(search.new);
    if (search.new) setNewRun(true);
  }
  useEffect(() => {
    if (!search.new) return;
    const focusScore = search.new === "score";
    void navigate({ to: "/runs", search: search.run ? { run: search.run } : {}, replace: true });
    if (!focusScore) return;
    const t = window.setTimeout(() => {
      const form = document.querySelector<HTMLElement>('[data-testid="score-only-form"]');
      form?.scrollIntoView({ block: "start" });
      form?.querySelector<HTMLElement>("input")?.focus();
    }, 60);
    return () => window.clearTimeout(t);
  }, [search.new, search.run, navigate]);

  const all = meta.data?.run_categories ?? [];
  const cats = picked ?? all;

  const list = runs.data ?? [];
  const shown = live.data ?? list.find((r) => r.run_id === watchId) ?? list[0];
  const apiDown = isApiDown(live.error) || isApiDown(runs.error);
  const preview = usePackPreview(scoreStatuses, scoreMax, !apiDown);

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Pipeline runs" sub="The latest run first: its result, then what changed, then the log.">
        <Button variant="primary" data-testid="run-new" onClick={() => setNewRun(true)} disabled={apiDown}
          title={isLive ? "A run is live: you can look at the forms, but you cannot start a second run" : undefined}>
          <Plus className="size-4" aria-hidden /> New run
        </Button>
      </PageHeader>
      <div className="min-h-0 flex-1 space-y-4 overflow-auto p-6">
        {apiDown && (
          <ErrorState error={live.error ?? runs.error} title="The API is down" retry={() => { void live.refetch(); void runs.refetch(); }} />
        )}
        {shown ? <RunPanel run={shown} live={shown.run_id === live.data?.run_id} stale={apiDown} /> : runs.isPending ? <p className="text-sm text-dim">Loading runs…</p> : <p className="text-sm text-dim">No runs yet.</p>}
        <D.Root open={newRun} onOpenChange={setNewRun}>
          <D.Portal>
            <D.Overlay className="fixed inset-0 z-40 bg-bg/60" />
            <D.Content aria-describedby={undefined} data-testid="run-new-drawer"
              className="fixed inset-y-0 right-0 z-50 flex w-[min(720px,100vw)] flex-col gap-4 overflow-auto border-l border-line-strong bg-panel p-6 shadow-(--shadow)">
              <div className="flex items-center gap-2">
                <D.Title className="text-lg font-semibold text-ink">New run</D.Title>
                <span className="text-xs text-dim">Run all scrapes, packs and scores. Score only skips the scrape.</span>
                <D.Close aria-label="Close new run" data-testid="run-new-close" className="ml-auto text-dim hover:text-ink">
                  <X className="size-4" aria-hidden />
                </D.Close>
              </div>
                <form
                  aria-label="Run all"
                  data-testid="run-all-form"
                  className="flex flex-wrap items-end gap-4 pos-panel p-4"
                  onSubmit={(e) => {
                    e.preventDefault();
                    start.mutate(
                      { mode: "run-all", categories: cats, limit, parallel, max_queries: maxQueries, max_jobs: 0 },
                      { onSuccess: (r) => { setWatchId(r.run_id); setNewRun(false); } },
                    );
                  }}
                >
                  <fieldset className="flex flex-col gap-1">
                    <legend className="mb-1 text-xs text-dim">Cards</legend>
                    <div className="flex gap-3">
                      {all.map((c) => (
                        <label key={c} className="inline-flex items-center gap-1.5 text-sm text-ink">
                          <input type="checkbox" className="size-4 accent-(--action)" checked={cats.includes(c)} data-testid={`run-cat-${c}`}
                            onChange={(e) => setCats(e.target.checked ? [...cats, c] : cats.filter((x) => x !== c))} />
                          {c}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  <label className="flex flex-col gap-1 text-xs text-dim">
                    Jobs per query
                    <input type="number" min={1} max={500} value={limit} onChange={(e) => setLimit(Number(e.target.value))} className="h-8 w-24 rounded-md border border-line-strong bg-bg px-2 text-sm text-ink" />
                  </label>
                  <label className="flex flex-col gap-1 text-xs text-dim">
                    Cards at once
                    <input type="number" min={1} max={3} value={parallel} onChange={(e) => setParallel(Number(e.target.value))} className="h-8 w-20 rounded-md border border-line-strong bg-bg px-2 text-sm text-ink" />
                  </label>
                  <label className="flex flex-col gap-1 text-xs text-dim">
                    Queries per card (0 = all)
                    <input type="number" min={0} value={maxQueries} onChange={(e) => setMaxQueries(Number(e.target.value))} className="h-8 w-24 rounded-md border border-line-strong bg-bg px-2 text-sm text-ink" />
                  </label>
                  <Button type="submit" variant="primary" size="lg" disabled={isLive || start.isPending || !cats.length || apiDown} data-testid="run-start">
                    {start.isPending ? "Starting…" : isLive ? "A run is live" : "▶ Run all"}
                  </Button>
                  {start.isError && <p role="alert" className="w-full text-sm text-fail" data-testid="run-start-error">Could not start: {errorText(start.error)}</p>}
                </form>
                <ScoreOnlyForm
                  statuses={scoreStatuses}
                  onStatuses={setScoreStatuses}
                  maxJobs={scoreMax}
                  onMaxJobs={setScoreMax}
                  preview={preview.data}
                  previewError={preview.isError ? errorText(preview.error) : null}
                  blocked={start.isPending ? "starting" : isLive ? "live" : apiDown ? "down" : null}
                  onStart={() => start.mutate(scoreOnlyBody(scoreStatuses, scoreMax), { onSuccess: (r) => { setWatchId(r.run_id); setNewRun(false); } })}
                />
            </D.Content>
          </D.Portal>
        </D.Root>
        <UrlIntakeForm />
        <section aria-label="Run history" className="pos-panel">
          <h2 className="panel-title flex! border-b border-line px-4 py-2.5">History</h2>
          <table className="w-full text-sm" data-testid="run-history">
            <thead>
              <tr className="text-left text-xs text-dim">
                <th className="px-4 py-1.5 font-medium">Run</th><th className="font-medium">State</th><th className="font-medium">Health</th><th className="font-medium">Started</th>
                <th className="font-medium">Cards</th><th className="font-medium">Error</th>
              </tr>
            </thead>
            <tbody>
              {list.map((r) => {
                const look = runLook(r.state);
                return (
                  <tr key={r.run_id} className={cn("border-t border-line", shown?.run_id === r.run_id && "bg-row-selected")}>
                    <td className="px-4 py-1.5">
                      <button type="button" data-testid="run-history-open" className="num text-ink underline-offset-2 hover:underline" onClick={() => setWatchId(r.run_id)}>{r.run_id}</button>
                    </td>
                    <td className={cn(look.tone === "fail" ? "text-fail" : look.tone === "ok" ? "text-ok" : "text-ink")}><span aria-hidden>{look.glyph}</span> {look.text}</td>
                    <td><HealthBadge health={r.health} state={r.state} testid="run-history-health" /></td>
                    <td className="text-dim">{when(r.started_at)}</td>
                    <td className="text-dim">{isScoreOnly(r) ? `Score only: ${runStatuses(r).join(", ")}` : Object.keys(r.streams).join(", ") || "–"}</td>
                    <td className="max-w-md truncate text-dim" title={r.error ?? ""}>{r.error ?? ""}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}
