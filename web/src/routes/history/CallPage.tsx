import { Link, Navigate, useParams } from "@tanstack/react-router";
import { ArrowLeft, Pause, Play, SkipBack, SkipForward, Square } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useJevCall, useJevCalls, useJevJobCalls, useMeta } from "@/api/queries";
import { PageHeader } from "@/components/AppShell";
import { ErrorState, Loading } from "@/components/ErrorState";
import { Button } from "@/components/ui/button";
import {
  batchRows, compactHistorySearch, replay, REPLAY_IDLE, STEP_MS, type Replay, type ReplayEvent,
} from "@/domain/history";
import { usePrefersReducedMotion } from "@/lib/motion";
import { JevDiagram } from "./JevDiagram";
import { JobTimeline, when } from "./JobTimeline";
import { QuestionPanel } from "./QuestionPanel";
import { CallJobActions } from "./CallJobActions";
import { useHistorySearch } from "./HistoryPage";

const parseId = (raw: unknown): number | null => {
  const n = typeof raw === "string" && /^\d+$/.test(raw) ? Number(raw) : NaN;
  return Number.isSafeInteger(n) ? n : null;
};

export function CallPage() {
  const params = useParams({ strict: false });
  const id = parseId(params.callId);
  const [s] = useHistorySearch();
  const meta = useMeta();
  const base = useJevCall(id);
  const threshold = meta.data?.jev.threshold ?? null;
  const routeCall = base.data?.call;
  const runId = s.run ?? routeCall?.run_id ?? null;
  const kind = routeCall?.call_kind === "canary" ? "canary" : s.kind;
  const batch = useJevCalls(runId, kind);
  const ids = useMemo(
    () => (batch.data && threshold !== null ? batchRows(batch.data.rows, { ...s, run: runId, kind }, threshold).map((r) => r.call.id) : []),
    [batch.data, threshold, s, runId, kind],
  );
  const [rp, setRp] = useState<Replay>(REPLAY_IDLE);
  const state = replay(rp, { type: "resize" }, ids.length);
  const send = (e: ReplayEvent) => setRp((cur) => replay(replay(cur, { type: "resize" }, ids.length), e, ids.length));
  useEffect(() => {
    if (state.mode !== "playing") return;
    const t = window.setTimeout(() => setRp((cur) => replay(cur, { type: "tick" }, ids.length)), STEP_MS);
    return () => window.clearTimeout(t);
  }, [state, ids.length]);

  const shownId = state.mode === "idle" ? id : ids[state.index] ?? id;
  const shown = useJevCall(shownId);
  const call = shown.data?.call;
  const jobCalls = useJevJobCalls(call?.ref_id ?? null, call?.base_url || null);
  const reduced = usePrefersReducedMotion();

  if (id === null) return <Navigate to="/history" />;
  const back = { ...compactHistorySearch(s), ...(runId ? { run: runId } : {}) };
  return (
    <div className="flex h-full flex-col">
      <PageHeader title={call ? `JEV call #${call.id}` : "JEV call"}
        sub={call ? `${call.run_id} · ${when(call.created_at)} · ${call.call_kind === "canary" ? "canary, " : ""}${call.question_set} questions${call.attempt > 1 ? ` · try ${call.attempt}` : ""}` : undefined}>
        <Link to="/history" search={back} data-testid="history-back" className="inline-flex items-center gap-1 text-sm text-dim hover:text-ink">
          <ArrowLeft className="size-4" aria-hidden /> All calls in this run
        </Link>
      </PageHeader>
      <div className="min-h-0 flex-1 space-y-4 overflow-auto px-6 py-4">
        {base.isError ? <ErrorState error={base.error} title="Could not load this call" retry={() => void base.refetch()} />
          : !shown.data || !call || threshold === null ? <Loading what="the call" />
          : (
            <>
              <ReplayBar state={state} size={ids.length} send={send} reduced={reduced} />
              {call.call_kind !== "canary" && call.base_url && <CallJobActions jobKey={{ base_url: call.base_url, ref_id: call.ref_id }} />}
              {call.origin === "stats_backfill" && (
                <p className="rounded-md border border-line bg-card px-3 py-2 text-xs text-dim" data-testid="call-rebuilt">
                  Rebuilt from the run's stats file: this run was scored before calls were stored. No choice distributions or
                  request hash, and the ad call holds the job's total latency and tokens.
                </p>
              )}
              {call.error_category && (
                <p role="alert" className="rounded-md border border-fail/50 px-3 py-2 text-sm text-ink" data-testid="call-error">
                  This call failed: <span className="text-fail">{call.error_category.replace("_", " ")}</span>. JEV gave no answers, so
                  no outcome is drawn from it.
                </p>
              )}
              <section key={call.id} className={reduced ? "" : "history-in"} aria-label="Call diagram"
                aria-live={state.mode === "playing" ? "polite" : undefined}>
                <div className="rounded-md border border-line bg-panel p-4">
                  <JevDiagram call={call} threshold={threshold} mayBeCut={shown.data.may_be_cut} flowing={!reduced} />
                </div>
              </section>
              <QuestionPanel detail={shown.data} call={call} />
              <section aria-label="This job across runs" className="rounded-md border border-line bg-card p-4">
                <h2 className="panel-title mb-3">This job across runs</h2>
                {jobCalls.isError ? <ErrorState error={jobCalls.error} title="Could not load the job's calls" />
                  : jobCalls.data ? <JobTimeline calls={jobCalls.data} threshold={threshold} current={call.id} />
                  : <Loading what="runs" />}
              </section>
            </>
          )}
      </div>
    </div>
  );
}

function ReplayBar({ state, size, send, reduced }: { state: Replay; size: number; send: (e: ReplayEvent) => void; reduced: boolean }) {
  const at = state.mode === "idle" ? null : state.index + 1;
  const status = state.mode === "idle" ? `Replay steps through the ${size} calls of this view, one decision at a time.`
    : `${state.mode === "playing" ? "Replaying" : "Paused at"} call ${at} of ${size}`;
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="replay-bar" data-replay={state.mode} data-index={state.mode === "idle" ? undefined : state.index}>
      {state.mode === "playing" ? (
        <Button size="sm" data-testid="replay-pause" onClick={() => send({ type: "pause" })}><Pause className="size-4" aria-hidden /> Pause</Button>
      ) : (
        <Button size="sm" data-testid="replay-play" disabled={size === 0} onClick={() => send({ type: "play" })}>
          <Play className="size-4" aria-hidden /> {state.mode === "paused" && state.index < size - 1 ? "Resume" : "Replay"}
        </Button>
      )}
      <Button size="sm" variant="ghost" aria-label="Previous call" data-testid="replay-prev" disabled={size === 0} onClick={() => send({ type: "step", by: -1 })}><SkipBack className="size-4" aria-hidden /></Button>
      <Button size="sm" variant="ghost" aria-label="Next call" data-testid="replay-next" disabled={size === 0} onClick={() => send({ type: "step", by: 1 })}><SkipForward className="size-4" aria-hidden /></Button>
      {state.mode !== "idle" && (
        <Button size="sm" variant="ghost" data-testid="replay-stop" onClick={() => send({ type: "stop" })}><Square className="size-4" aria-hidden /> Stop</Button>
      )}
      <span className="text-sm text-dim" role="status" data-testid="replay-status">{status}</span>
      {reduced && <span className="text-xs text-dim">Reduced motion: no flowing wires or fades.</span>}
    </div>
  );
}

export function JobCallsRedirect() {
  const params = useParams({ strict: false });
  const ref = typeof params.refId === "string" ? params.refId : null;
  const q = useJevJobCalls(ref, null);
  if (q.isError) return <div className="p-6"><ErrorState error={q.error} title="Could not load the job's calls" /></div>;
  if (!q.data) return <Loading what="the job's calls" />;
  const ad = q.data.filter((c) => c.question_set === "ad" && c.call_kind === "ad");
  const last = ad.findLast((c) => !c.error_category) ?? ad.at(-1);
  if (!last) return <p className="p-6 text-sm text-dim" data-testid="job-no-calls">JEV has no stored call for this job yet.</p>;
  return <Navigate to="/history/$callId" params={{ callId: String(last.id) }} replace />;
}
