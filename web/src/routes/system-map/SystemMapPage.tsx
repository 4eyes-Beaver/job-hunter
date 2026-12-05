import { useNavigate, useSearch } from "@tanstack/react-router";
import { useCallback, useMemo, useState } from "react";
import { useAnalytics, useFacets, useLiveRun, useMeta, useRunById, useRunChecks, useRunEvents, useRuns, useRunSearch } from "@/api/queries";
import { PageHeader } from "@/components/AppShell";
import { parseMapSearch, type MapData } from "@/domain/systemMap";
import { RunPicker } from "./RunPicker";
import { SystemMapView } from "./SystemMapView";
import { useReducedMotion } from "./useReducedMotion";

export function SystemMapPage() {
  const raw = useSearch({ strict: false });
  const search = parseMapSearch(raw);
  const navigate = useNavigate();
  const live = useLiveRun();
  const runs = useRuns(Boolean(live.data));
  const [query, setQuery] = useState("");
  const found = useRunSearch(query);
  const pickedInList = search.run ? (runs.data ?? []).find((r) => r.run_id === search.run) ?? found.data?.find((r) => r.run_id === search.run) : undefined;
  const byId = useRunById(search.run && !pickedInList ? search.run : null);
  const newest = live.data ?? runs.data?.[0];
  const run = search.run ? (live.data?.run_id === search.run ? live.data : pickedInList ?? byId.data) : newest;
  const runId = run?.run_id ?? null;
  const isLive = Boolean(live.data && live.data.run_id === runId);
  const events = useRunEvents(runId, isLive);
  const checks = useRunChecks(runId, isLive, run?.finished_at ?? null);
  const facets = useFacets();
  const meta = useMeta();
  const analytics = useAnalytics(null);
  const reduced = useReducedMotion();
  const data: MapData = useMemo(() => ({
    facets: facets.data, meta: meta.data, analytics: analytics.data, run,
    events: events.data?.events, checks: checks.data?.checks,
  }), [facets.data, meta.data, analytics.data, run, events.data, checks.data]);
  const onQuery = useCallback((q: string) => setQuery(q), []);
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="System map" sub="How a job moves through job_hunter. Counts are live; pick a run to replay it in 5, 10 or 20 s." />
      <div className="flex min-h-0 flex-1 flex-col overflow-auto">
        <SystemMapView
          data={data}
          events={events.data?.events ?? []}
          reducedMotion={reduced}
          autoReplay={search.replay}
          initialNode={search.node}
          onNavigate={(l) => void navigate({ to: l.to, search: l.search ?? {} })}
          picker={(
            <RunPicker recent={runs.data ?? []} found={found.data} searching={found.isFetching} onQuery={onQuery} picked={run}
              onPick={(r) => void navigate({ to: "/system-map", search: { ...raw, run: r.run_id }, replace: true })} />
          )}
        />
      </div>
    </div>
  );
}
