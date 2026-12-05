import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { Keyboard, Lock, LockOpen, Save, Search, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { downloadCsv, errorText } from "@/api/client";
import { jobId, keyOf, type JobId } from "@/api/keys";
import { useAnalytics, useFacets, useJobs, useMeta } from "@/api/queries";
import type { JobDetail, JobRow, SortKey, Status } from "@/api/types";
import { ErrorState } from "@/components/ErrorState";
import { PageHeader } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { MultiMenu } from "@/components/ui/menu";
import {
  chipsOf, compactSearch, FLAG_KINDS, isStatus, PAGE_SIZES, parseRegisterSearch, toQuery, VIEWS, viewStatuses, type RegisterSearch,
} from "@/domain/filters";
import { unlockLatch, unlockScope } from "@/domain/status";
import { TIER_LOOK, TIERS, type Tier } from "@/domain/tier";
import { TONE_TEXT } from "@/domain/tone";
import { adHref, decisionFor, isOpenAdKey, isTypingTarget, step } from "@/domain/triage";
import { notify } from "@/lib/notices";
import { ALL_COLUMNS, updateSettings, useSettings, type ColumnId } from "@/lib/settings";
import { useDecidedToday } from "@/lib/today";
import { cn } from "@/lib/cn";
import { BulkBar } from "./BulkBar";
import { Drawer, FocusMode } from "./Drawer";
import { COLUMN_LABEL, Grid, LOW_VALUE } from "./Grid";
import { HotkeyOverlay } from "./Overlays";
import { useDecisions } from "./useDecisions";
import { unscoredCount } from "@/domain/runs";
import { flagLabel } from "@/domain/health";
import { StatusChips } from "@/components/StatusChips";

function save(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const asRecord = (v: unknown): Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v) ? Object.fromEntries(Object.entries(v)) : {};

export function RegisterPage() {
  const raw = useSearch({ strict: false });
  const s = useMemo(() => parseRegisterSearch(raw), [raw]);
  const navigate = useNavigate();
  const go = useCallback(
    (next: RegisterSearch, replace = false) => void navigate({ to: "/register", search: compactSearch(next), replace }),
    [navigate],
  );

  const settings = useSettings();
  const meta = useMeta();
  const facets = useFacets();
  const analytics = useAnalytics(null);
  const query = useMemo(() => toQuery(s), [s]);
  const jobs = useJobs(query);
  const rows = useMemo(() => jobs.data?.rows ?? [], [jobs.data]);
  const total = jobs.data?.total ?? 0;

  const [unlockOn, setUnlockState] = useState(false);
  const [latch] = useState(() => unlockLatch(setUnlockState));
  const setUnlockOn = latch.set;
  const takeUnlock = latch.take;
  const { decide, undo, canUndo, pending } = useDecisions();
  const decided = useDecidedToday();

  const [selected, setSelected] = useState<Map<JobId, JobRow>>(new Map());
  const [focusIndex, setFocusIndex] = useState(-1);
  const [focusJob, setFocusJob] = useState<JobDetail | null>(null);
  const [showKeys, setShowKeys] = useState(false);
  const [saving, setSaving] = useState(false);
  const [viewName, setViewName] = useState("");
  const [qState, setQState] = useState({ src: s.q, text: s.q });
  if (qState.src !== s.q) setQState({ src: s.q, text: s.q });
  const qText = qState.text;
  const setQText = (text: string) => setQState({ src: s.q, text });
  const rowEls = useRef<Array<HTMLTableRowElement | null>>([]);
  const searchEl = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (qText === s.q) return;
    const t = setTimeout(() => go({ ...s, q: qText, page: 0 }, true), 300);
    return () => clearTimeout(t);
  }, [qText, s, go]);

  const openKey = s.job ? keyOf(s.job) : null;
  const drawerOpen = openKey !== null;
  const visible: ColumnId[] = settings.columns.filter((c) => !(drawerOpen && LOW_VALUE.includes(c)));

  const focusRow = useCallback((i: number) => {
    setFocusIndex(i);
    rowEls.current[i]?.focus();
  }, []);

  const open = useCallback((r: JobRow) => go({ ...s, job: jobId(r) }), [go, s]);
  const close = useCallback(() => {
    go({ ...s, job: null });
    const i = rows.findIndex((r) => s.job && jobId(r) === s.job);
    setTimeout(() => focusRow(i >= 0 ? i : Math.max(0, focusIndex)), 0);
  }, [go, s, rows, focusRow, focusIndex]);

  const current: JobRow | undefined = rows[focusIndex] ?? (s.job ? rows.find((r) => jobId(r) === s.job) : undefined);

  const decideRows = useCallback(
    async (targets: JobRow[], status: Status) => {
      await decide(targets.map((r) => ({ base_url: r.base_url, ref_id: r.ref_id })), status, takeUnlock());
    },
    [decide, takeUnlock],
  );

  const exportCsv = useCallback(async () => {
    try {
      const blob = selected.size
        ? await downloadCsv("/api/export.csv", {
            method: "POST",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ items: [...selected.values()].map((r) => ({ base_url: r.base_url, ref_id: r.ref_id })) }),
          })
        : await downloadCsv(`/api/export.csv?${new URLSearchParams(
            Object.entries(toQuery({ ...s, page: 0 })).flatMap(([k, v]): Array<[string, string]> =>
              k === "limit" || k === "offset" || v === null || v === undefined ? [] : Array.isArray(v) ? v.map((x) => [k, String(x)]) : [[k, String(v)]],
            ),
          ).toString()}`);
      save(blob, "job_register.csv");
    } catch (e) {
      notify({ tone: "error", text: `Export failed: ${errorText(e)}` });
    }
  }, [selected, s]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (focusJob || showKeys) return;
      if (e.key === "Escape" && drawerOpen) {
        e.preventDefault();
        close();
        return;
      }
      if (isTypingTarget(e.target) || e.altKey || e.metaKey) return;
      if (e.ctrlKey) {
        if (e.key.toLowerCase() === "z") {
          e.preventDefault();
          void undo();
        }
        return;
      }
      const k = e.key;
      if (k === "?") return setShowKeys(true);
      if (k === "/") {
        e.preventDefault();
        return searchEl.current?.focus();
      }
      if (k === "j" || k === "k") {
        e.preventDefault();
        const i = step(focusIndex, k === "j" ? 1 : -1, rows.length);
        focusRow(i);
        const r = rows[i];
        if (drawerOpen && r) go({ ...s, job: jobId(r) }, true);
        return;
      }
      if (isOpenAdKey(k, e.shiftKey)) {
        const target = drawerOpen ? rows.find((r) => jobId(r) === s.job) ?? current : current;
        const href = adHref(target?.link);
        if (href) window.open(href, "_blank", "noopener,noreferrer");
        return;
      }
      if ((k === "Enter" || k === "o") && current) return open(current);
      if (k === "x" && current) {
        setSelected((m) => {
          const n = new Map(m);
          const id = jobId(current);
          if (n.has(id)) n.delete(id); else n.set(id, current);
          return n;
        });
        return;
      }
      if (k === "u") return void undo();
      if (k === "f" && drawerOpen) {
        document.querySelector<HTMLButtonElement>('[data-testid="tab-description"]')?.click();
        setTimeout(() => document.querySelector<HTMLButtonElement>('[data-testid="focus-mode-open"]')?.click(), 0);
        return;
      }
      const status = decisionFor(k, e.shiftKey);
      if (status) {
        const target = drawerOpen ? rows.find((r) => jobId(r) === s.job) ?? current : current;
        if (target) void decideRows([target], status);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [focusJob, showKeys, drawerOpen, close, undo, focusIndex, rows, focusRow, go, s, current, open, decideRows]);

  const counts = facets.data?.by_status ?? {};
  const viewCount = (statuses: readonly Status[]) =>
    statuses.length ? statuses.reduce((n, st) => n + (counts[st] ?? 0), 0) : facets.data?.total;
  const chips = chipsOf(s);
  const selRows = [...selected.values()].map((r) => rows.find((x) => jobId(x) === jobId(r)) ?? r);
  const first = total ? s.page * s.size + 1 : 0;
  const last = Math.min(total, (s.page + 1) * s.size);
  const pages = Math.max(1, Math.ceil(total / s.size));
  const queueTotal = viewCount(viewStatuses("queue")) ?? 0;

  const onSort = (k: SortKey) =>
    go({ ...s, sort: k, order: s.sort === k && s.order === "desc" ? "asc" : "desc", page: 0 });

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Job register" sub={`${s.status.length ? s.status.join(", ") : VIEWS.find((v) => v.id === s.view)?.label ?? ""} · ${decided} decided today · ${queueTotal} in the work queue`}>
        <label className="relative">
          <span className="sr-only">Search title, company, ref or description</span>
          <Search className="pointer-events-none absolute top-2 left-2.5 size-4 text-dim" aria-hidden />
          <input
            ref={searchEl}
            data-testid="search"
            value={qText}
            onChange={(e) => setQText(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && e.currentTarget.blur()}
            placeholder="Search title, company, ref, description"
            className="h-8 w-80 rounded-md border border-line-strong bg-card pr-8 pl-8 text-sm text-ink placeholder:text-dim"
          />
          <kbd className="absolute top-1.5 right-2 rounded border border-line px-1 font-mono text-xs text-dim" aria-hidden>/</kbd>
        </label>
        <Button onClick={() => void exportCsv()} data-testid="export-csv">Export CSV</Button>
        <Button variant="ghost" aria-label="Keyboard shortcuts" data-testid="hotkeys-open" onClick={() => setShowKeys(true)}>
          <Keyboard className="size-4" aria-hidden /> ?
        </Button>
      </PageHeader>

      {}
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-6 py-2">
        <div role="tablist" aria-label="Views" className="flex flex-wrap gap-1.5">
          {VIEWS.map((v) => (
            <button
              key={v.id}
              type="button"
              role="tab"
              aria-selected={s.view === v.id && !s.status.length}
              data-testid={`view-${v.id}`}
              onClick={() => go({ ...s, view: v.id, status: [], page: 0 })}
              className={cn(
                "rounded-full border px-3 py-1 text-sm",
                s.view === v.id && !s.status.length ? "border-selected bg-card text-ink" : "border-line text-dim hover:text-ink",
              )}
            >
              {v.label} <span className="num text-xs text-dim">{viewCount(v.statuses) ?? ""}</span>
            </button>
          ))}
        </div>
        {(analytics.data?.no_reply_due ?? 0) > 0 && (
          <Link to="/analytics" className="rounded-full border border-amber/60 px-3 py-1 text-sm text-amber" data-testid="follow-up-callout">
            Follow-up <span className="num">{analytics.data?.no_reply_due}</span>
          </Link>
        )}
        {settings.savedViews.map((v) => (
          <span key={v.name} className="inline-flex items-center rounded-full border border-dashed border-line text-sm">
            <button type="button" className="py-1 pr-1 pl-3 text-ink" onClick={() => {
              try {
                go(parseRegisterSearch(asRecord(JSON.parse(v.search))));
              } catch {
                notify({ tone: "error", text: `Saved view “${v.name}” is damaged. Delete it and save it again.` });
              }
            }} data-testid="saved-view">
              {v.name}
            </button>
            <button
              type="button"
              aria-label={`Delete saved view ${v.name}`}
              className="px-2 text-dim hover:text-ink"
              onClick={() => updateSettings({ savedViews: settings.savedViews.filter((x) => x.name !== v.name) })}
            >
              <X className="size-3" aria-hidden />
            </button>
          </span>
        ))}
        <div className="ml-auto flex items-center gap-2">
          {saving ? (
            <form
              className="flex items-center gap-1"
              onSubmit={(e) => {
                e.preventDefault();
                const name = viewName.trim();
                if (!name) return;
                const rest = { ...compactSearch({ ...s, job: null, page: 0 }) };
                updateSettings({ savedViews: [...settings.savedViews.filter((x) => x.name !== name), { name, search: JSON.stringify(rest) }] });
                setSaving(false);
                setViewName("");
              }}
            >
              <input
                autoFocus
                aria-label="Saved view name"
                data-testid="save-view-name"
                value={viewName}
                onChange={(e) => setViewName(e.target.value)}
                onKeyDown={(e) => e.key === "Escape" && setSaving(false)}
                className="h-8 w-40 rounded-md border border-line-strong bg-card px-2 text-sm text-ink"
                placeholder="View name"
              />
              <Button type="submit" size="sm" data-testid="save-view-confirm">Save</Button>
            </form>
          ) : (
            <Button size="sm" variant="ghost" onClick={() => setSaving(true)} data-testid="save-view">
              <Save className="size-3.5" aria-hidden /> Save view
            </Button>
          )}
        </div>
      </div>

      <TierBar
        tier={s.tier}
        counts={jobs.data?.tier_counts}
        sortedByTier={s.sort === "tier"}
        onTier={(tier) => go({ ...s, tier, page: 0 })}
        onSortByTier={() => go({ ...s, sort: "tier", order: "desc", page: 0 })}
      />

      <div className="flex flex-wrap items-center gap-2 px-6 py-2">
        <MultiMenu
          label="Board" testId="filter-board"
          options={(meta.data?.boards ?? []).map((b) => ({ value: b, label: b, count: facets.data?.by_board[b] }))}
          selected={s.board} onChange={(board) => go({ ...s, board, page: 0 })}
        />
        <MultiMenu
          label="Category" testId="filter-category"
          options={(meta.data?.categories ?? []).map((c) => ({ value: c, label: c, count: facets.data?.by_category[c] }))}
          selected={s.category} onChange={(category) => go({ ...s, category, page: 0 })}
        />
        <MultiMenu
          label="Lane" testId="filter-lane"
          options={(meta.data?.lanes ?? []).map((l) => ({ value: l, label: l.replaceAll("_", " "), count: facets.data?.by_lane[l] }))}
          selected={s.lane} onChange={(lane) => go({ ...s, lane, page: 0 })}
        />
        <MultiMenu
          label="JEV" testId="filter-decision"
          options={[
            { value: "accept", label: "Accept", count: facets.data?.by_decision.accept },
            { value: "reject", label: "Reject", count: facets.data?.by_decision.reject },
            { value: "none", label: "Not scored", count: facets.data ? unscoredCount(facets.data.by_decision) : undefined },
          ]}
          selected={s.decision} onChange={(decision) => go({ ...s, decision, page: 0 })}
        />
        <label className="inline-flex h-8 items-center gap-2 rounded-md border border-line-strong bg-card px-2.5 text-sm text-ink">
          <input
            type="checkbox"
            data-testid="filter-fs"
            checked={s.fs === "yes"}
            onChange={(e) => go({ ...s, fs: e.target.checked ? "yes" : null, page: 0 })}
            className="size-4 accent-(--action)"
          />
          Financial services only
        </label>
        <label className="inline-flex h-8 items-center gap-2 rounded-md border border-line-strong bg-card px-2.5 text-sm text-ink">
          ANZSCO at least
          <select
            data-testid="filter-anzsco"
            value={s.minAnzsco ?? ""}
            onChange={(e) => go({ ...s, minAnzsco: e.target.value ? Number(e.target.value) : null, page: 0 })}
            className="bg-card text-ink"
          >
            <option value="">any</option>
            {[20, 40, 50, 60, 70, 80].map((n) => <option key={n} value={n}>{n}/100</option>)}
          </select>
        </label>
        <label className="inline-flex h-8 items-center gap-2 rounded-md border border-line-strong bg-card px-2.5 text-sm text-ink">
          Check scoring
          <select data-testid="filter-flag" value={s.flag ?? ""} className="bg-card text-ink"
            onChange={(e) => go({ ...s, flag: FLAG_KINDS.find((f) => f === e.target.value) ?? null, page: 0 })}>
            <option value="">any</option>
            {FLAG_KINDS.map((f) => <option key={f} value={f}>{flagLabel(f)} ({facets.data?.by_flag?.[f] ?? 0})</option>)}
          </select>
        </label>
        <MultiMenu
          label="Columns" testId="column-chooser" isFilter={false}
          options={ALL_COLUMNS.map((c) => ({ value: c, label: COLUMN_LABEL[c] }))}
          selected={settings.columns}
          onChange={(next) => {
            const cols = ALL_COLUMNS.filter((c) => next.includes(c));
            if (cols.length) updateSettings({ columns: cols });
          }}
        />
        <div className="ml-auto flex items-center gap-2">
          <Button
            size="sm"
            variant={unlockOn ? "danger" : "default"}
            aria-pressed={unlockOn}
            data-testid="unlock-toggle"
            onClick={() => setUnlockOn(!unlockOn)}
            title="Unlock lets your next change (one row or one bulk move) overwrite a locked status (Pending review, Passed, Applied, Interview, Rejected). Then the locks are on again."
          >
            {unlockOn ? <LockOpen className="size-3.5" aria-hidden /> : <Lock className="size-3.5" aria-hidden />}
            {unlockOn ? "Unlocked for 1 change" : "Locks on"}
          </Button>
          <Button size="sm" disabled={!canUndo || pending} onClick={() => void undo()} data-testid="undo">
            Undo <kbd className="font-mono text-xs text-dim" aria-hidden>U</kbd>
          </Button>
        </div>
      </div>

      <div className="flex items-center gap-2 px-6 pt-2">
        <span className="text-xs text-dim">By status</span>
        <StatusChips selected={s.status} onPick={(st) => go({ ...s, view: "all", status: st && isStatus(st) ? [st] : [], page: 0 })} />
      </div>
      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 px-6 pb-2" aria-label="Active filters" data-testid="filter-chips">
          {chips.map((c) => (
            <span key={c.id} className="inline-flex items-center gap-1 rounded-full border border-line bg-card py-0.5 pr-1 pl-2.5 text-xs text-ink">
              {c.label}
              <button type="button" aria-label={`Remove filter ${c.label}`} onClick={() => go(c.without)} className="rounded-full p-0.5 text-dim hover:text-ink">
                <X className="size-3" aria-hidden />
              </button>
            </span>
          ))}
          <button type="button" className="text-xs text-dim underline-offset-2 hover:text-ink hover:underline" data-testid="clear-filters"
            onClick={() => go({ ...parseRegisterSearch({}), view: s.view, sort: s.sort, order: s.order, size: s.size })}>
            Clear all
          </button>
        </div>
      )}

      <div className="flex min-h-0 flex-1 border-t border-line">
        <div className="flex min-w-0 flex-1 flex-col">
          <div className="min-h-0 flex-1 overflow-auto">
            {jobs.isError ? (
              <div className="p-6"><ErrorState error={jobs.error} retry={() => void jobs.refetch()} title="Could not load the register" /></div>
            ) : jobs.isPending ? (
              <p className="p-6 text-sm text-dim" role="status">Loading rows…</p>
            ) : rows.length === 0 ? (
              <p className="p-6 text-sm text-dim" data-testid="empty">No rows match these filters.</p>
            ) : (
              <Grid
                rows={rows}
                visible={visible}
                density={settings.density}
                sort={s.sort}
                order={s.order}
                onSort={onSort}
                selected={new Set(selected.keys())}
                onToggle={(r) => setSelected((m) => {
                  const n = new Map(m);
                  const id = jobId(r);
                  if (n.has(id)) n.delete(id); else n.set(id, r);
                  return n;
                })}
                onToggleAll={(on) => setSelected((m) => {
                  const n = new Map(m);
                  rows.forEach((r) => (on ? n.set(jobId(r), r) : n.delete(jobId(r))));
                  return n;
                })}
                focusIndex={focusIndex}
                onFocusIndex={setFocusIndex}
                openId={s.job}
                onOpen={open}
                rowRef={(i, el) => (rowEls.current[i] = el)}
                total={total}
                offset={s.page * s.size}
              />
            )}
          </div>
          <BulkBar
            rows={selRows}
            meta={meta.data}
            unlock={unlockScope(unlockOn)}
            pending={pending}
            onApply={(st) => void decideRows(selRows, st).then(() => setSelected(new Map()))}
            onExport={() => void exportCsv()}
            onClear={() => setSelected(new Map())}
          />
          <footer className="flex items-center gap-3 border-t border-line bg-panel px-4 py-2 text-xs text-dim" data-testid="pager">
            <span data-testid="row-range">
              Rows <span className="num text-ink">{first}–{last}</span> of <span className="num text-ink">{total}</span>
            </span>
            <span>· sorted by {s.sort.replaceAll("_", " ")} {s.order === "desc" ? "↓" : "↑"}</span>
            {jobs.isFetching && <span role="status">· refreshing</span>}
            <label className="ml-auto flex items-center gap-1">
              Rows per page
              <select value={s.size} onChange={(e) => go({ ...s, size: Number(e.target.value), page: 0 })} className="bg-panel text-ink" data-testid="page-size">
                {PAGE_SIZES.map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
            <span className="num">Page {s.page + 1} of {pages}</span>
            <Button size="sm" disabled={s.page === 0} onClick={() => go({ ...s, page: s.page - 1 })} data-testid="page-prev" aria-label="Previous page">‹ Prev</Button>
            <Button size="sm" disabled={s.page + 1 >= pages} onClick={() => go({ ...s, page: s.page + 1 })} data-testid="page-next" aria-label="Next page">Next ›</Button>
          </footer>
        </div>
        {openKey && (
          <Drawer
            jobKey={openKey}
            onClose={close}
            unlockOn={unlockOn}
            onDecide={(st) => void decide([openKey], st, takeUnlock())}
            onFocusMode={setFocusJob}
          />
        )}
      </div>
      {focusJob && <FocusMode job={focusJob} onClose={() => setFocusJob(null)} />}
      {showKeys && <HotkeyOverlay onClose={() => setShowKeys(false)} />}
    </div>
  );
}

function TierBar({ tier, counts, sortedByTier, onTier, onSortByTier }: {
  tier: Tier | null;
  counts: Record<string, number> | undefined;
  sortedByTier: boolean;
  onTier: (t: Tier | null) => void;
  onSortByTier: () => void;
}) {
  const all = counts ? TIERS.reduce((n, t) => n + (counts[t] ?? 0), 0) : undefined;
  const seg = (on: boolean) =>
    cn("px-3 py-1 text-sm first:rounded-l-md last:rounded-r-md", on ? "bg-card-2 text-ink" : "text-dim hover:text-ink");
  return (
    <div className="flex flex-wrap items-center gap-3 border-b border-line px-6 py-2">
      <span className="text-xs text-dim" id="tier-bar-label">Match tier</span>
      <div role="radiogroup" aria-labelledby="tier-bar-label" data-testid="tier-filter" className="inline-flex divide-x divide-line rounded-md border border-line-strong bg-card">
        <button type="button" role="radio" aria-checked={tier === null} data-testid="tier-all" className={seg(tier === null)} onClick={() => onTier(null)}>
          All <span className="num text-xs text-dim">{all ?? ""}</span>
        </button>
        {TIERS.map((t) => (
          <button
            key={t}
            type="button"
            role="radio"
            aria-checked={tier === t}
            title={TIER_LOOK[t].rule}
            data-testid={`tier-${t}`}
            className={seg(tier === t)}
            onClick={() => onTier(tier === t ? null : t)}
          >
            <span aria-hidden className={cn("mr-1", TONE_TEXT[TIER_LOOK[t].tone])}>●</span>
            {TIER_LOOK[t].label} <span className="num text-xs text-dim" data-testid={`tier-count-${t}`}>{counts?.[t] ?? ""}</span>
          </button>
        ))}
      </div>
      <Button size="sm" variant="ghost" data-testid="sort-by-tier" disabled={sortedByTier} onClick={onSortByTier}>
        {sortedByTier ? "Sorted by tier" : "Sort by tier"}
      </Button>
    </div>
  );
}
