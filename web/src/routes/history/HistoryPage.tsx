import { useNavigate, useSearch } from "@tanstack/react-router";
import { flexRender, getCoreRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { useEffect, useMemo, useRef, useState } from "react";
import { useJevCalls, useJevRuns, useMeta } from "@/api/queries";
import { usePrefersReducedMotion } from "@/lib/motion";
import { JevFlow } from "./JevFlow";
import { PageHeader } from "@/components/AppShell";
import { ErrorState, Loading } from "@/components/ErrorState";
import { TierChip } from "@/components/job/StatusPill";
import { TONE_FILL, TONE_TEXT } from "@/domain/tone";
import { flagLabel } from "@/domain/health";
import {
  batchRows, compactHistorySearch, emptyColumns, hidesRejects, OUTCOME_LOOK, OUTCOMES, pageOf, parseHistorySearch, summarise, withPage,
  toggleSort, type BatchRow, type BatchSummary, type HistorySearch, type HistorySort, type HistoryTab,
} from "@/domain/history";
import { isTypingTarget, step } from "@/domain/triage";
import { whyLine } from "@/domain/why";
import { pct } from "@/domain/jev";
import { TIER_LOOK, TIERS } from "@/domain/tier";
import { cn } from "@/lib/cn";
import { questionLabel } from "./labels";
import { when } from "./JobTimeline";


export function useHistorySearch(): [HistorySearch, (next: HistorySearch) => void] {
  const raw = useSearch({ strict: false });
  const s = useMemo(() => parseHistorySearch(raw), [raw]);
  const navigate = useNavigate();
  return [s, (next) => {
    void navigate({ to: "/history", search: compactHistorySearch(withPage(s, next)) });
  }];
}

export function HistoryPage() {
  const [s, setS] = useHistorySearch();
  const runs = useJevRuns();
  const meta = useMeta();
  const runId = s.run ?? runs.data?.[0]?.run_id ?? null;
  const calls = useJevCalls(runId, s.kind);
  const threshold = meta.data?.jev.threshold ?? null;
  const rows = useMemo(
    () => (calls.data && threshold !== null ? batchRows(calls.data.rows, s, threshold) : []),
    [calls.data, threshold, s],
  );
  const unfiltered = useMemo(
    () => (calls.data && threshold !== null ? batchRows(calls.data.rows, { ...s, outcome: null, tier: null, error: null, rejects: true }, threshold) : []),
    [calls.data, threshold, s],
  );
  const summary = summarise(unfiltered);
  const rebuilt = calls.data?.rows.some((r) => r.origin === "stats_backfill") ?? false;
  const run = runs.data?.find((r) => r.run_id === runId);
  const reduced = usePrefersReducedMotion();

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="JEV history" sub="Every stored JEV call: what went in, what JEV answered, and what it decided.">
        <label className="flex items-center gap-2 text-xs text-dim">
          Run
          <select data-testid="history-run" value={runId ?? ""} onChange={(e) => setS({ ...s, run: e.target.value || null })}
            className="rounded-md border border-line-strong bg-card px-2 py-1 text-sm text-ink">
            {(runs.data ?? []).map((r) => (
              <option key={r.run_id} value={r.run_id}>{r.run_id} · {r.calls} calls{r.errors ? ` · ${r.errors} failed` : ""}</option>
            ))}
          </select>
        </label>
      </PageHeader>
      <div className="min-h-0 flex-1 overflow-auto px-6 py-4">
        {runs.isError ? <ErrorState error={runs.error} retry={() => void runs.refetch()} title="Could not load JEV runs" />
          : runs.isPending || meta.isPending ? <Loading what="JEV runs" />
          : !runId ? <p className="text-sm text-dim" data-testid="history-empty">No JEV calls are stored yet. Run a scoring run with the key set.</p>
          : (
            <>
              <Tabs s={s} setS={setS} />
              <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
                <KindToggle s={s} setS={setS} />
                {run && <span className="text-xs text-dim">{when(run.first_at)}</span>}
                {rebuilt && (
                  <span data-testid="history-rebuilt" className="rounded border border-line px-2 py-0.5 text-xs text-dim"
                    title="This run was scored before calls were stored. Its rows come from the run's stats file: no choice distributions, no request hash, and the ad row holds the job's total latency and tokens.">
                    Rebuilt from run stats
                  </span>
                )}
                {s.tab === "calls" && s.kind === "ad" && (
                  <label className="flex items-center gap-1.5 text-xs text-dim" title="Off: only Accept and Borderline, the calls you may act on">
                    <input type="checkbox" data-testid="history-show-rejects" checked={!hidesRejects(s)} disabled={Boolean(s.outcome || s.error)}
                      onChange={(e) => setS({ ...s, rejects: e.target.checked })} />
                    Show rejects and unknown ({summary.outcomes.reject + summary.outcomes.unknown})
                  </label>
                )}
                {s.tab === "calls" && <span className="ml-auto text-xs text-dim" data-testid="history-shown">{rows.length} of {unfiltered.length} {s.kind === "canary" ? "golden jobs" : "jobs"}</span>}
                {s.tab === "flow" && <span className="ml-auto text-xs text-dim" data-testid="flow-scope">One particle per {s.kind === "canary" ? "golden-job" : "job"} decision (the ad call). Filters of the Calls tab do not apply.</span>}
              </div>
              {s.tab === "calls" && <Summary summary={summary} s={s} setS={setS} />}
              {calls.isError ? <ErrorState error={calls.error} retry={() => void calls.refetch()} title="Could not load the calls" />
                : calls.isPending ? <Loading what="calls" />
                : s.tab === "flow" ? (
                  <div role="tabpanel" id="history-panel-flow" aria-labelledby="history-tab-flow">
                    <JevFlow calls={calls.data.rows} threshold={threshold ?? 0.5} kind={s.kind} runId={runId} reducedMotion={reduced} />
                  </div>
                )
                : (
                  <div role="tabpanel" id="history-panel-calls" aria-labelledby="history-tab-calls">
                    <CallTable rows={rows} s={s} setS={setS} />
                  </div>
                )}
            </>
          )}
      </div>
    </div>
  );
}

function Tabs({ s, setS }: { s: HistorySearch; setS: (n: HistorySearch) => void }) {
  const tab = (id: HistoryTab, label: string) => (
    <button type="button" role="tab" id={`history-tab-${id}`} aria-selected={s.tab === id} aria-controls={`history-panel-${id}`}
      data-testid={`history-tab-${id}`} onClick={() => setS({ ...s, tab: id })}
      className={cn("-mb-px border-b-2 px-3 py-1.5 text-sm", s.tab === id ? "border-selected text-ink" : "border-transparent text-dim hover:text-ink")}>
      {label}
    </button>
  );
  return (
    <div role="tablist" aria-label="JEV history views" className="mb-3 flex gap-1 border-b border-line" data-testid="history-tabs">
      {tab("calls", "Calls")}
      {tab("flow", "Batch flow")}
    </div>
  );
}

function KindToggle({ s, setS }: { s: HistorySearch; setS: (n: HistorySearch) => void }) {
  const seg = (on: boolean) => cn("px-3 py-1 text-sm first:rounded-l-md last:rounded-r-md", on ? "bg-card-2 text-ink" : "text-dim hover:text-ink");
  return (
    <div role="radiogroup" aria-label="Calls" data-testid="history-kind" className="inline-flex divide-x divide-line rounded-md border border-line-strong bg-card">
      <button type="button" role="radio" aria-checked={s.kind === "ad"} data-testid="history-kind-ad" className={seg(s.kind === "ad")}
        onClick={() => setS({ ...s, kind: "ad" })}>Jobs</button>
      <button type="button" role="radio" aria-checked={s.kind === "canary"} data-testid="history-kind-canary" className={seg(s.kind === "canary")}
        onClick={() => setS({ ...s, kind: "canary" })}>Canary</button>
    </div>
  );
}

function Summary({ summary, s, setS }: { summary: BatchSummary; s: HistorySearch; setS: (n: HistorySearch) => void }) {
  const total = summary.rows || 1;
  const chip = (on: boolean) => cn("rounded-md border px-2 py-1 text-left text-sm", on ? "border-selected/70 bg-card-2" : "border-line-strong bg-card hover:bg-card-2");
  return (
    <section aria-label="Summary" data-testid="history-summary" className="mb-4 grid gap-3 lg:grid-cols-[1.4fr_1fr_auto_auto]">
      <div className="rounded-md border border-line bg-card p-3">
        <p className="mb-2 text-xs text-dim">Decision</p>
        <div className="mb-2 flex h-2.5 overflow-hidden rounded-full bg-card-2" aria-hidden>
          {OUTCOMES.map((o) => (
            <span key={o} className={TONE_FILL[OUTCOME_LOOK[o].tone]} style={{ width: `${(summary.outcomes[o] / total) * 100}%` }} />
          ))}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {OUTCOMES.map((o) => (
            <button key={o} type="button" data-testid={`history-outcome-${o}`} aria-pressed={s.outcome === o} className={chip(s.outcome === o)}
              onClick={() => setS({ ...s, outcome: s.outcome === o ? null : o })}>
              <span aria-hidden className={cn("mr-1", TONE_TEXT[OUTCOME_LOOK[o].tone])}>{OUTCOME_LOOK[o].glyph}</span>
              {OUTCOME_LOOK[o].label} <span className="num text-ink" data-testid={`history-outcome-count-${o}`}>{summary.outcomes[o]}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="rounded-md border border-line bg-card p-3">
        <p className="mb-2 text-xs text-dim">Match tier (working calls)</p>
        <div className="flex flex-wrap gap-1.5">
          {TIERS.map((t) => (
            <button key={t} type="button" data-testid={`history-tier-${t}`} aria-pressed={s.tier === t} title={TIER_LOOK[t].rule}
              className={chip(s.tier === t)} onClick={() => setS({ ...s, tier: s.tier === t ? null : t })}>
              <span aria-hidden className={cn("mr-1", TONE_TEXT[TIER_LOOK[t].tone])}>●</span>
              {TIER_LOOK[t].label} <span className="num text-ink" data-testid={`history-tier-count-${t}`}>{summary.tiers[t]}</span>
            </button>
          ))}
        </div>
      </div>
      <button type="button" data-testid="history-errors" aria-pressed={s.error === "any"}
        className={cn(chip(s.error === "any"), "p-3")} onClick={() => setS({ ...s, error: s.error === "any" ? null : "any" })}>
        <span className="block text-xs text-dim">Failed calls</span>
        <span className={cn("display-num text-2xl font-semibold", summary.errors ? "text-fail" : "text-ink")} data-testid="history-error-count">{summary.errors}</span>
      </button>
      <div className="rounded-md border border-line bg-card p-3" data-testid="history-latency">
        <p className="text-xs text-dim">Latency per call</p>
        <p className="num text-ink"><span className="text-xs text-dim">p50 </span>{ms(summary.p50)} <span className="ml-2 text-xs text-dim">p95 </span>{ms(summary.p95)}</p>
      </div>
    </section>
  );
}

const ms = (n: number | null): string => (n === null ? "–" : `${n} ms`);

function columns(): ColumnDef<BatchRow>[] {
  return [
    { id: "job", header: "Job", cell: ({ row: { original: r } }) => (
      <div className="min-w-0">
        <p className="truncate text-sm font-medium text-ink" title={r.call.title}>{r.call.title || r.call.ref_id}</p>
        <p className="truncate text-xs text-dim">{r.call.company} · {r.call.source}</p>
      </div>
    ) },
    { id: "outcome", header: "Decision", cell: ({ row: { original: r } }) => {
      const look = OUTCOME_LOOK[r.outcome];
      return <span className={cn("text-xs whitespace-nowrap", TONE_TEXT[look.tone])} data-testid="history-row-outcome" data-outcome={r.outcome}>
        <span aria-hidden className="mr-1">{look.glyph}</span>{look.label}</span>;
    } },
    { id: "why", header: "Why", cell: ({ row: { original: r } }) => {
      const why = whyLine({ reason: r.call.reason, fsRoster: r.call.fs_roster, fitLevel: r.call.fit_level });
      return why ? <span className="line-clamp-2 text-xs text-dim" title={r.call.reason ?? ""} data-testid="history-row-why">{why}</span>
        : <span className="text-xs text-dim">–</span>;
    } },
    { id: "anzsco", header: "ANZSCO", cell: ({ row: { original: r } }) => <Num v={r.call.anzsco_score} /> },
    { id: "fit", header: "Fit", cell: ({ row: { original: r } }) => <Num v={r.call.fit_score} /> },
    { id: "tier", header: "Tier", cell: ({ row: { original: r } }) => <TierChip anzsco={r.call.anzsco_score} fit={r.call.fit_score} /> },
    { id: "p", header: "Deciding p", cell: ({ row: { original: r } }) => (
      <span className="num text-sm text-ink" title={r.call.deciding_question ? questionLabel(r.call.deciding_question) : undefined}>{pct(r.call.deciding_p)}</span>
    ) },
    { id: "latency", header: "Latency", cell: ({ row: { original: r } }) => <span className="num text-sm text-ink">{ms(r.call.latency_ms)}</span> },
    { id: "error", header: "Error", cell: ({ row: { original: r } }) => (
      r.call.error_category ? <span className="text-xs text-fail" data-testid="history-row-error">✕ {r.call.error_category.replace("_", " ")}</span> : <span className="text-xs text-dim">–</span>
    ) },
    { id: "flags", header: "Flags", cell: ({ row: { original: r } }) => (
      <span className="flex flex-wrap gap-1">
        {(r.call.flags ?? []).length > 0 && (
          <span className="rounded border border-amber/60 px-1 text-[11px] whitespace-nowrap text-amber" data-testid="history-row-flag"
            title={(r.call.flags ?? []).map(flagLabel).join(", ")}>▲ Check scoring{(r.call.flags ?? []).length > 1 ? ` (${(r.call.flags ?? []).length})` : ""}</span>
        )}
        {r.call.desc_truncated && <span className="rounded border border-amber/60 px-1 text-[11px] text-amber" title="The ad sent to JEV is shorter than the stored ad">cut</span>}
        {r.call.attempt > 1 && <span className="rounded border border-line px-1 text-[11px] text-dim">try {r.call.attempt}</span>}
      </span>
    ) },
  ];
}

const SORTABLE: Partial<Record<string, HistorySort>> = { anzsco: "anzsco", fit: "fit", tier: "tier", p: "p", latency: "latency" };
const WIDTH: Record<string, string> = {
  job: "", why: "w-64", outcome: "w-28", anzsco: "w-20", fit: "w-16", tier: "w-28", p: "w-24", latency: "w-24", error: "w-28", flags: "w-36",
};

function Num({ v }: { v: number | null }) {
  return <span className="num text-sm text-ink">{v === null ? "–" : Math.round(v)}</span>;
}

function CallTable({ rows, s, setS }: { rows: BatchRow[]; s: HistorySearch; setS: (n: HistorySearch) => void }) {
  const cols = useMemo(columns, []);
  const navigate = useNavigate();
  const hidden = useMemo(() => Object.fromEntries([...emptyColumns(rows)].map((id) => [id, false])), [rows]);
  const pg = useMemo(() => pageOf(rows, s.page), [rows, s.page]);
  const [focus, setFocus] = useState(-1);
  const rowEls = useRef<(HTMLTableRowElement | null)[]>([]);
  const open = (id: number) => void navigate({ to: "/history/$callId", params: { callId: String(id) }, search: compactHistorySearch(s) });
  const pageRows = pg.rows;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isTypingTarget(e.target) || e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "j" || e.key === "k") {
        e.preventDefault();
        const i = step(focus, e.key === "j" ? 1 : -1, pageRows.length);
        setFocus(i);
        rowEls.current[i]?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [focus, pageRows.length]);
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({ data: pageRows, columns: cols, getCoreRowModel: getCoreRowModel(), manualSorting: true,
    getRowId: (r) => String(r.call.id), state: { columnVisibility: hidden } });
  if (rows.length === 0) return <p className="py-6 text-center text-sm text-dim" data-testid="history-no-rows">No calls match these filters.</p>;
  return (
    <div>
      <table className="w-full table-fixed border-separate border-spacing-0 text-left" aria-label="JEV calls" data-testid="history-table">
        <thead className="sticky top-0 z-10 bg-panel">
          <tr>
            {table.getFlatHeaders().filter((h) => h.column.getIsVisible()).map((h) => {
              const key = SORTABLE[h.id];
              const active = key === s.sort;
              const dir = s.order === "asc" ? "ascending" : "descending";
              return (
                <th key={h.id} scope="col" aria-sort={active ? dir : "none"} className={cn("border-b border-line px-3 py-2 text-xs font-medium text-dim", WIDTH[h.id])}>
                  {key ? (
                    <button type="button" data-testid={`history-sort-${h.id}`} data-order={active ? s.order : undefined}
                      className={cn("hover:text-ink", active && "text-ink")} onClick={() => setS(toggleSort(s, key))}>
                      {flexRender(h.column.columnDef.header, h.getContext())}{active && (s.order === "asc" ? " ↑" : " ↓")}
                    </button>
                  ) : flexRender(h.column.columnDef.header, h.getContext())}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {table.getRowModel().rows.map((r, i) => (
            <tr key={r.id} tabIndex={0} data-testid="history-row" data-call={r.original.call.id} data-outcome={r.original.outcome}
              ref={(el) => { rowEls.current[i] = el; }} onFocus={() => setFocus(i)}
              className="cursor-pointer hover:bg-row-hover focus-visible:bg-row-selected" onClick={() => open(r.original.call.id)}
              onKeyDown={(e) => { if (e.key === "Enter") open(r.original.call.id); }}>
              {r.getVisibleCells().map((c) => (
                <td key={c.id} className="border-b border-line px-3 py-1.5 align-middle">{flexRender(c.column.columnDef.cell, c.getContext())}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex items-center gap-2 px-3 py-2 text-xs text-dim" data-testid="history-pager">
        <span className="num" data-testid="history-page-range">{pg.from}–{pg.to} of {pg.total}</span>
        <span className="ml-auto">J / K move · Enter opens</span>
        <button type="button" data-testid="history-page-prev" disabled={pg.page <= 1}
          className="rounded-md border border-line-strong px-2 py-1 text-ink disabled:opacity-50" onClick={() => setS({ ...s, page: pg.page - 1 })}>Previous</button>
        <span className="num">Page {pg.page} of {pg.pages}</span>
        <button type="button" data-testid="history-page-next" disabled={pg.page >= pg.pages}
          className="rounded-md border border-line-strong px-2 py-1 text-ink disabled:opacity-50" onClick={() => setS({ ...s, page: pg.page + 1 })}>Next</button>
      </div>
    </div>
  );
}

