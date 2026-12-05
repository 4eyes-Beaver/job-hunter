import { Link } from "@tanstack/react-router";
import { ExternalLink, Lock, Maximize2, X } from "lucide-react";
import { useCallback, useEffect, useRef, type KeyboardEvent, type PointerEvent } from "react";
import { useApplyDesk, useDeskQueue, useDeskSync, useJob, useMeta } from "@/api/queries";
import type { JobDetail, JobKey, Status } from "@/api/types";
import { ErrorState, Loading } from "@/components/ErrorState";
import { EvidenceLadder } from "@/components/job/EvidenceLadder";
import { BigScore } from "@/components/job/Score";
import { LockBadge, StatusPill, TierChip } from "@/components/job/StatusPill";
import { Button, Kbd } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { decisionWord, familyLabel, verdictText } from "@/domain/jev";
import { adHref, KEY_GROUPS, keyId, keyLabel } from "@/domain/triage";
import { appliedDate, lockOutcome, showsAppliedDate, statusLook, unlockScope, writerLabel } from "@/domain/status";
import { flagLabel } from "@/domain/health";
import { clampDrawer, updateSettings, useSettings } from "@/lib/settings";
import { cn } from "@/lib/cn";

const when = (iso: string | null | undefined): string =>
  iso ? new Date(iso).toLocaleString("en-AU", { dateStyle: "medium", timeStyle: "short" }) : "–";

function Verdict({ job }: { job: JobDetail }) {
  const v = verdictText(job.jev_decision, job.evidence);
  const reject = job.jev_decision === "reject";
  return (
    <section
      aria-label="JEV verdict"
      className={cn("rounded-lg border p-4", job.jev_decision === "accept" ? "border-ok/50" : "border-line")}
    >
      <div className="flex items-start gap-6">
        <BigScore value={job.anzsco_score} label="ANZSCO 224712 match" primary />
        <BigScore value={job.fit_score} label="Fit score" />
        <div className="min-w-0 flex-1">
          <p data-testid="verdict-headline" className={cn("text-base text-ink", reject && "font-semibold")}>
            <span aria-hidden className="mr-1">{reject ? "✕" : job.jev_decision === "accept" ? "✓" : "?"}</span>
            {v.headline}
          </p>
          {v.detail && <p className="mt-1 text-sm text-dim">{v.detail}</p>}
        </div>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
        <dt className="text-dim">Role family</dt>
        <dd className="text-ink">{job.jev_family ? familyLabel(job.jev_family) : "–"}</dd>
        <dt className="text-dim">Financial services</dt>
        <dd className="text-ink">
          {job.is_financial_services === null ? "Unknown" : job.is_financial_services ? "Yes" : "No"}
          {job.financial_services_source && <span className="text-dim"> · {job.financial_services_source}</span>}
        </dd>
        <dt className="text-dim">Model</dt>
        <dd className="num text-ink">{job.jev_model ?? "–"}</dd>
      </dl>
    </section>
  );
}

function Actions({ job, onDecide, unlockOn }: { job: JobDetail; onDecide: (s: Status) => void; unlockOn: boolean }) {
  const meta = useMeta();
  const scope = unlockScope(unlockOn);
  const kept = (to: Status) => meta.data !== undefined && lockOutcome(meta.data, job.status, to, scope) === "kept";
  const forward = meta.data?.allowed_forward[job.status] ?? [];
  return (
    <div className="space-y-2">
      {KEY_GROUPS.map((g) => (
        <div
          key={g.group}
          role="group"
          aria-label={g.group === "triage" ? "Set status" : "Application"}
          data-testid={`drawer-group-${g.group}`}
          className={cn("grid grid-cols-[5.5rem_1fr] items-start gap-2", g.group === "application" && "border-t border-dashed border-line pt-2")}
        >
          <span className="pt-1.5 text-xs font-medium text-dim">{g.label}</span>
          <div className="flex flex-wrap items-center gap-1.5">
            {g.keys.map((d) => {
              const locked = kept(d.status);
              return (
                <Button
                  key={d.status}
                  size="sm"
                  data-testid={`drawer-set-${keyId(d)}`}
                  aria-keyshortcuts={keyLabel(d)}
                  aria-description={locked ? "Locked. The server keeps the current status unless Unlock is on." : undefined}
                  disabled={job.status === d.status}
                  onClick={() => onDecide(d.status)}
                >
                  {locked && <Lock aria-hidden className="size-3 text-amber" />}
                  {statusLook(d.status).short} <Kbd>{keyLabel(d)}</Kbd>
                </Button>
              );
            })}
          </div>
        </div>
      ))}
      {job.lock && !unlockOn && (
        <p className="w-full pt-1 text-xs text-dim" data-testid="drawer-lock-note">
          {job.lock === "protected"
            ? forward.length
              ? `${statusLook(job.status).short} is protected. Moves to ${forward.map((f) => statusLook(f).short).join(" or ")} pass. Locked for other moves: press Unlock.`
              : `Locked: ${statusLook(job.status).short} is protected. Press Unlock to move it.`
            : `Your triage moves Pending review in one step (${(meta.data?.user_forward[job.status] ?? []).map((f) => statusLook(f).short).join(", ")}). Undo puts it back. Other moves: press Unlock.`}
        </p>
      )}
    </div>
  );
}

const QUEUEABLE: readonly Status[] = ["New", "Watch", "Apply", "Pending Review", "In queue"];

function DeskPanel({ job }: { job: JobDetail }) {
  const key: JobKey = { base_url: job.base_url, ref_id: job.ref_id };
  const show = QUEUEABLE.includes(job.status);
  const desk = useApplyDesk(key, show || !!job.metadata?.apply_desk);
  const { add, remove } = useDeskQueue();
  const sync = useDeskSync();
  const d = desk.data;
  const finished = job.status === "In queue" && d?.state === "done";
  useEffect(() => {
    if (finished) sync.mutate();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [finished]);
  if (!show) return null;
  const error = add.error ?? remove.error;
  const queued = job.status === "In queue";
  return (
    <div className="mt-2 rounded-md border border-line p-2 text-sm" data-testid="drawer-desk">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-dim">Apply desk</span>
        {!queued && (
          <Button size="sm" data-testid="desk-add" disabled={add.isPending} onClick={() => add.mutate(key)}>
            Add to queue
          </Button>
        )}
        {queued && d?.state === "queued" && (
          <Button size="sm" variant="ghost" data-testid="desk-remove" disabled={remove.isPending} onClick={() => remove.mutate(key)}>
            Remove from queue
          </Button>
        )}
        {queued && <span className="text-xs text-dim" data-testid="desk-state">Claude Code state: {d?.state ?? "queued"}</span>}
      </div>
      {d && d.files.length > 0 && (
        <ul className="mt-1 text-xs text-dim" data-testid="desk-files">
          {d.files.map((f) => <li key={f}>{f}</li>)}
        </ul>
      )}
      {error && <p className="mt-1 text-xs text-amber" role="alert" data-testid="desk-error">{error.message}</p>}
    </div>
  );
}

function History({ job }: { job: JobDetail }) {
  if (!job.history.length) return <p className="text-sm text-dim">No history yet.</p>;
  return (
    <ol className="space-y-2" data-testid="history-list">
      {job.history.map((h, i) => (
        <li key={i} className="grid grid-cols-[9rem_1fr] gap-3 text-sm">
          <span className="num text-xs text-dim">{when(h.at)}</span>
          <span className="text-ink">
            {h.event === "status" ? `${h.from_status ?? "?"} → ${h.to_status ?? "?"}` : h.event.replace("_", " ")}
            {h.event === "status" && writerLabel(h.by) && <span className="ml-1 text-xs text-dim" data-testid="history-by">{writerLabel(h.by)}</span>}
            {h.forced && <span className="ml-1 text-xs text-amber">(unlocked)</span>}
            {h.source === "stamp" && <span className="ml-1 text-xs text-dim">(from stamp)</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function Drawer(props: {
  jobKey: JobKey;
  onClose: () => void;
  onDecide: (s: Status) => void;
  onFocusMode: (job: JobDetail) => void;
  unlockOn: boolean;
}) {
  const { jobKey, onClose, onDecide, onFocusMode, unlockOn } = props;
  const q = useJob(jobKey);
  const { drawerWidth } = useSettings();
  const ref = useRef<HTMLElement>(null);
  const drag = useRef<{ x: number; w: number } | null>(null);

  useEffect(() => {
    ref.current?.focus({ preventScroll: true });
  }, [jobKey.base_url, jobKey.ref_id]);

  const onDown = (e: PointerEvent<HTMLDivElement>) => {
    drag.current = { x: e.clientX, w: drawerWidth };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onMove = (e: PointerEvent<HTMLDivElement>) => {
    if (!drag.current) return;
    updateSettings({ drawerWidth: clampDrawer(drag.current.w + (drag.current.x - e.clientX)) });
  };
  const onKey = useCallback(
    (e: KeyboardEvent<HTMLDivElement>) => {
      if (e.key === "ArrowLeft") updateSettings({ drawerWidth: clampDrawer(drawerWidth + 20) });
      if (e.key === "ArrowRight") updateSettings({ drawerWidth: clampDrawer(drawerWidth - 20) });
    },
    [drawerWidth],
  );

  const job = q.data;
  const ad = adHref(job?.link);
  return (
    <aside
      ref={ref}
      tabIndex={-1}
      role="region"
      aria-label={job ? `Job details: ${job.title}` : "Job details"}
      data-testid="drawer"
      className="relative flex min-h-0 shrink-0 flex-col border-l border-line bg-panel focus-visible:outline-none"
      style={{ width: drawerWidth }}
    >
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize details panel"
        aria-valuemin={360}
        aria-valuemax={560}
        aria-valuenow={drawerWidth}
        tabIndex={0}
        data-testid="drawer-resize"
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={() => (drag.current = null)}
        onKeyDown={onKey}
        className="absolute inset-y-0 -left-1 z-10 w-2 cursor-col-resize hover:bg-selected/30 focus-visible:bg-selected/40"
      />
      {q.isPending && <Loading what="job" />}
      {q.isError && <div className="p-4"><ErrorState error={q.error} retry={() => void q.refetch()} title="Could not load this job" /></div>}
      {job && (
        <>
          <header className="border-b border-line p-4">
            <div className="flex items-center gap-2 text-xs text-dim">
              <span>{job.cluster}</span>
              {ad ? (
                <a href={ad} target="_blank" rel="noreferrer" data-testid="drawer-ref-link" title="Open the job ad on its board"
                  className="num underline-offset-2 hover:text-ink hover:underline">{job.ref_id}</a>
              ) : <span className="num">{job.ref_id}</span>}
              <span className="ml-auto">J / K move · Shift+O ad · Esc closes</span>
              <button type="button" onClick={onClose} aria-label="Close details" data-testid="drawer-close" className="text-dim hover:text-ink">
                <X className="size-4" aria-hidden />
              </button>
            </div>
            <div className="mt-1 flex items-start gap-2">
              <h2 className="min-w-0 flex-1 text-lg font-semibold text-ink">
                {ad ? (
                  <a href={ad} target="_blank" rel="noreferrer" data-testid="drawer-title-link" title="Open the job ad on its board"
                    className="underline-offset-4 hover:underline">{job.title}</a>
                ) : job.title}
              </h2>
              {ad && (
                <a href={ad} target="_blank" rel="noreferrer" data-testid="drawer-open-ad" aria-keyshortcuts="Shift+O"
                  className="mt-0.5 inline-flex shrink-0 items-center gap-1.5 rounded-md border border-line-strong bg-card px-2.5 py-1 text-sm text-ink hover:bg-card-2">
                  Open job ad <ExternalLink className="size-3.5" aria-hidden /> <Kbd>Shift+O</Kbd>
                </a>
              )}
            </div>
            <p className="text-sm text-dim">
              {job.company} · {job.location} · first seen {when(job.first_seen_at)}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <StatusPill status={job.status} />
              {job.lock && <LockBadge lock={job.lock} />}
              {job.applied_at && showsAppliedDate(job.status) && (
                <span className="num text-xs text-dim" data-testid="drawer-applied-at">Applied {appliedDate(job.applied_at)}</span>
              )}
              <TierChip anzsco={job.anzsco_score} fit={job.fit_score} />
              <span className="text-xs text-dim">JEV: {decisionWord(job.jev_decision)}</span>
              <Link to="/history/job/$refId" params={{ refId: job.ref_id }} data-testid="drawer-jev-history"
                className="text-xs text-action underline-offset-2 hover:underline">JEV calls</Link>
            </div>
            {job.jev_reason && (
              <p className="mt-2 border-l-2 border-line-strong pl-2 text-sm text-ink" data-testid="drawer-reason">
                <span className="text-dim">Why JEV said {decisionWord(job.jev_decision).toLowerCase()}: </span>{job.jev_reason}
              </p>
            )}
            <div className="mt-3">
              <Actions job={job} onDecide={onDecide} unlockOn={unlockOn} />
              <DeskPanel job={job} />
            </div>
          </header>
          <Tabs defaultValue="evidence" className="flex min-h-0 flex-1 flex-col">
            <TabsList aria-label="Job detail sections">
              <TabsTrigger value="evidence" data-testid="tab-evidence">Evidence</TabsTrigger>
              <TabsTrigger value="description" data-testid="tab-description">Description</TabsTrigger>
              <TabsTrigger value="history" data-testid="tab-history">History</TabsTrigger>
              <TabsTrigger value="raw" data-testid="tab-raw">Raw</TabsTrigger>
            </TabsList>
            <TabsContent value="evidence" className="space-y-4">
              {job.flags.length > 0 && (
                <section aria-label="Check scoring" data-testid="drawer-flags" className="rounded-lg border border-amber/60 p-3 text-sm">
                  <h3 className="mb-1 text-xs font-semibold text-amber">Check scoring</h3>
                  {job.flags.map((f) => (
                    <p key={f.flag}><span aria-hidden className="text-amber">▲ </span><span className="font-medium text-ink">{flagLabel(f.flag)}.</span> <span className="text-dim">{f.detail} (run {f.run_id})</span></p>
                  ))}
                </section>
              )}
              <Verdict job={job} />
              {job.evidence ? <EvidenceLadder ev={job.evidence} /> : <p className="text-sm text-dim">No per-duty evidence for this row.</p>}
            </TabsContent>
            <TabsContent value="description">
              <div className="mb-2 flex justify-end">
                <Button size="sm" variant="ghost" onClick={() => onFocusMode(job)} data-testid="focus-mode-open">
                  <Maximize2 className="size-3.5" aria-hidden /> Focus mode <Kbd>F</Kbd>
                </Button>
              </div>
              <p className="text-sm leading-6 whitespace-pre-wrap text-ink">{job.description || "No description stored."}</p>
            </TabsContent>
            <TabsContent value="history"><History job={job} /></TabsContent>
            <TabsContent value="raw">
              <pre className="num overflow-auto rounded-md bg-card p-3 text-xs leading-5 text-ink" data-testid="raw-json">
                {JSON.stringify({ jev_reason: job.jev_reason, fit_evidence: job.fit_evidence, metadata: job.metadata }, null, 2)}
              </pre>
            </TabsContent>
          </Tabs>
        </>
      )}
    </aside>
  );
}

export function FocusMode({ job, onClose }: { job: JobDetail; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <div
      ref={ref}
      role="dialog"
      aria-modal="true"
      aria-label={`Focus mode: ${job.title}`}
      tabIndex={-1}
      data-testid="focus-mode"
      onKeyDown={(e) => e.key === "Escape" && onClose()}
      className="fixed inset-0 z-40 overflow-auto bg-bg/95 focus-visible:outline-none"
    >
      <article className="mx-auto max-w-2xl px-6 py-12">
        <div className="mb-6 flex items-start gap-4">
          <div className="flex-1">
            <h2 className="text-xl font-semibold text-ink">{job.title}</h2>
            <p className="text-sm text-dim">{job.company} · {job.location}</p>
          </div>
          <Button onClick={onClose} data-testid="focus-mode-close">Close <Kbd>Esc</Kbd></Button>
        </div>
        <p className="font-serif text-lg leading-8 whitespace-pre-wrap text-ink">{job.description}</p>
      </article>
    </div>
  );
}
