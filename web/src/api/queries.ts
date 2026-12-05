import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, fetchText, unwrap } from "./client";
import type { CallKind, FollowUpBody, JobKey, JobsQuery, RunStartBody, Status, Unlock } from "./types";

export const UI_API_VERSION = 2;

export const qk = {
  health: ["health"] as const,
  meta: ["meta"] as const,
  facets: ["facets"] as const,
  statusCounts: ["facets", "status-counts"] as const,
  jobs: (q: JobsQuery) => ["jobs", q] as const,
  job: (k: JobKey | null) => ["job", k?.base_url, k?.ref_id] as const,
  analytics: (days: number | null) => ["analytics", days] as const,
  runs: ["runs"] as const,
  runSearch: (q: string) => ["runs", "search", q] as const,
  live: ["runs", "live"] as const,
  run: (id: string) => ["runs", id] as const,
  packPreview: (statuses: readonly string[], maxJobs: number) => ["runs", "pack-preview", statuses, maxJobs] as const,
  log: (id: string, source: string) => ["runs", id, "log", source] as const,
  scoring: ["scoring"] as const,
  runHealth: ["runs", "health"] as const,
  checks: (id: string) => ["runs", id, "checks"] as const,
  events: (id: string) => ["runs", id, "events"] as const,
  fullLog: (id: string) => ["runs", id, "log", "full"] as const,
  integrity: ["integrity"] as const,
  jevRuns: ["jev", "runs"] as const,
  jevCalls: (runId: string | null, kind: CallKind) => ["jev", "calls", runId, kind] as const,
  jevCall: (id: number) => ["jev", "call", id] as const,
  jevJob: (refId: string, baseUrl: string | null) => ["jev", "job", refId, baseUrl] as const,
};

export function useHealth() {
  return useQuery({
    queryKey: qk.health,
    queryFn: async () => unwrap(await client.GET("/api/health")),
    refetchInterval: 15_000,
    retry: false,
  });
}

export function useMeta() {
  return useQuery({
    queryKey: qk.meta,
    queryFn: async () => unwrap(await client.GET("/api/meta")),
    staleTime: 60_000,
  });
}

export function useFacets() {
  return useQuery({ queryKey: qk.facets, queryFn: async () => unwrap(await client.GET("/api/facets")) });
}

export function useStatusCounts() {
  return useQuery({ queryKey: qk.statusCounts, queryFn: async () => unwrap(await client.GET("/api/status-counts")) });
}

export function useJobs(query: JobsQuery) {
  return useQuery({
    queryKey: qk.jobs(query),
    queryFn: async () => unwrap(await client.GET("/api/jobs/v2", { params: { query } })),
    placeholderData: keepPreviousData,
  });
}

export function useJob(key: JobKey | null) {
  return useQuery({
    queryKey: qk.job(key),
    enabled: key !== null,
    queryFn: async () =>
      key ? unwrap(await client.GET("/api/job", { params: { query: key } })) : null,
  });
}

export function useAnalytics(days: number | null) {
  return useQuery({
    queryKey: qk.analytics(days),
    queryFn: async () =>
      unwrap(await client.GET("/api/analytics", { params: { query: { days } } })),
  });
}

export function useLiveRun() {
  const qc = useQueryClient();
  return useQuery({
    queryKey: qk.live,
    queryFn: async () => {
      const run = unwrap(await client.GET("/api/runs/live")) ?? null;
      if (!run) await qc.refetchQueries({ queryKey: qk.runs, exact: true, type: "active" });
      return run;
    },
    refetchInterval: (q) => (q.state.data ? 2_000 : 15_000),
    retry: false,
  });
}

export function useRuns(live: boolean) {
  return useQuery({
    queryKey: qk.runs,
    queryFn: async () => unwrap(await client.GET("/api/runs", { params: { query: { limit: 20 } } })),
    refetchInterval: live ? 2_000 : false,
  });
}

export function useRunSearch(q: string) {
  const query = q.trim();
  return useQuery({
    queryKey: qk.runSearch(query),
    queryFn: async () => unwrap(await client.GET("/api/runs", { params: { query: { q: query, limit: 50 } } })),
    enabled: query.length > 0,
    staleTime: 30_000,
  });
}

export function useRunById(runId: string | null) {
  return useQuery({
    queryKey: qk.run(runId ?? ""),
    queryFn: async () => unwrap(await client.GET("/api/runs/{run_id}", { params: { path: { run_id: runId ?? "" } } })),
    enabled: Boolean(runId),
  });
}

export function useRunLog(runId: string | null, source: string, live: boolean) {
  return useQuery({
    queryKey: qk.log(runId ?? "", source),
    enabled: runId !== null,
    queryFn: async () =>
      runId
        ? unwrap(
            await client.GET("/api/runs/{run_id}/log", {
              params: { path: { run_id: runId }, query: { source, lines: 200 } },
            }),
          )
        : null,
    refetchInterval: live ? 2_000 : false,
  });
}

export function useRunHealth() {
  return useQuery({
    queryKey: qk.runHealth,
    queryFn: async () => unwrap(await client.GET("/api/health/checks")),
    refetchInterval: 60_000,
    retry: false,
  });
}

export const CHECKS_GRACE_MS = 3 * 60_000;

export const checksPending = (finishedAt: string | null, now: number): boolean =>
  finishedAt !== null && now - Date.parse(finishedAt) < CHECKS_GRACE_MS;

export function useRunChecks(runId: string | null, live: boolean, finishedAt: string | null) {
  return useQuery({
    queryKey: qk.checks(runId ?? ""),
    enabled: runId !== null && !live,
    queryFn: async () =>
      runId ? unwrap(await client.GET("/api/runs/{run_id}/checks", { params: { path: { run_id: runId } } })) : null,
    refetchInterval: (q) => (!q.state.data?.health && checksPending(finishedAt, Date.now()) ? 5_000 : false),
  });
}

export function useRunEvents(runId: string | null, live: boolean) {
  return useQuery({
    queryKey: qk.events(runId ?? ""),
    enabled: runId !== null,
    queryFn: async () =>
      runId ? unwrap(await client.GET("/api/runs/{run_id}/events", { params: { path: { run_id: runId } } })) : null,
    refetchInterval: live ? 2_000 : false,
  });
}

export function useFullRunLog(runId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: qk.fullLog(runId ?? ""),
    enabled: runId !== null && enabled,
    queryFn: () => fetchText(`/api/runs/${encodeURIComponent(runId ?? "")}/log/full`),
  });
}

export function useIntegrity() {
  return useQuery({
    queryKey: qk.integrity,
    queryFn: async () => unwrap(await client.GET("/api/integrity")),
    refetchInterval: 60_000,
  });
}

export function useScoring() {
  return useQuery({ queryKey: qk.scoring, queryFn: async () => unwrap(await client.GET("/api/scoring")) });
}

export function useBulkStatus() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (v: { items: JobKey[]; status: Status; unlock: Unlock }) =>
      unwrap(await client.POST("/api/status/bulk", { body: v })),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["jobs"] });
      void qc.invalidateQueries({ queryKey: ["job"] });
      void qc.invalidateQueries({ queryKey: qk.facets });
      void qc.invalidateQueries({ queryKey: ["analytics"] });
    },
  });
}

export function useApplyDesk(key: JobKey | null, enabled: boolean) {
  return useQuery({
    queryKey: ["job", "desk", key?.base_url, key?.ref_id] as const,
    enabled: enabled && key !== null,
    queryFn: async () => (key ? unwrap(await client.GET("/api/apply-desk", { params: { query: key } })) : null),
    refetchInterval: 15_000,
  });
}

export function useDeskQueue() {
  const qc = useQueryClient();
  const settle = () => {
    void qc.invalidateQueries({ queryKey: ["jobs"] });
    void qc.invalidateQueries({ queryKey: ["job"] });
    void qc.invalidateQueries({ queryKey: qk.facets });
  };
  return {
    add: useMutation({
      mutationFn: async (key: JobKey) => unwrap(await client.POST("/api/apply-desk/queue", { body: { ...key, recipient: "hiring_manager" } })),
      onSettled: settle,
    }),
    remove: useMutation({
      mutationFn: async (key: JobKey) =>
        unwrap(await client.DELETE("/api/apply-desk/queue", { params: { query: key } })),
      onSettled: settle,
    }),
  };
}

export function useDeskSync() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await client.POST("/api/apply-desk/sync")),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["jobs"] });
      void qc.invalidateQueries({ queryKey: ["job"] });
      void qc.invalidateQueries({ queryKey: qk.facets });
    },
  });
}

export function usePackPreview(statuses: readonly string[], maxJobs: number, enabled: boolean) {
  return useQuery({
    queryKey: qk.packPreview(statuses, maxJobs),
    enabled: enabled && statuses.length > 0,
    queryFn: async () =>
      unwrap(await client.GET("/api/runs/pack-preview", { params: { query: { statuses: [...statuses], max_jobs: maxJobs } } })),
    refetchInterval: 15_000,
    retry: false,
  });
}

export function useStartRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: RunStartBody) => {
      const started = unwrap(await client.POST("/api/runs", { body }));
      await qc.refetchQueries({ queryKey: qk.live, exact: true });
      return started;
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}

export function useResumeRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (runId: string) => {
      const started = unwrap(await client.POST("/api/runs/{run_id}/resume", { params: { path: { run_id: runId } } }));
      await qc.refetchQueries({ queryKey: qk.live, exact: true });
      return started;
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}

export function usePromoteNoReply() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => unwrap(await client.POST("/api/maintenance/promote-no-reply")),
    onSettled: () => {
      void qc.invalidateQueries();
    },
  });
}

export function useIntake() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (urls: string) => unwrap(await client.POST("/api/intake", { body: { urls } })),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["jobs"] });
      void qc.invalidateQueries({ queryKey: qk.facets });
    },
  });
}

export function useSetFollowUp() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: FollowUpBody) => unwrap(await client.POST("/api/follow-up", { body })),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["analytics"] });
      void qc.invalidateQueries({ queryKey: qk.facets });
    },
  });
}

export function useJevRuns() {
  return useQuery({ queryKey: qk.jevRuns, queryFn: async () => unwrap(await client.GET("/api/jev/runs")) });
}

export function useJevCalls(runId: string | null, kind: CallKind) {
  return useQuery({
    queryKey: qk.jevCalls(runId, kind),
    enabled: runId !== null,
    queryFn: async () =>
      unwrap(await client.GET("/api/jev/calls", { params: { query: { run_id: runId, kind: [kind], limit: 5000 } } })),
    placeholderData: keepPreviousData,
  });
}

export function useJevCall(id: number | null) {
  return useQuery({
    queryKey: qk.jevCall(id ?? -1),
    enabled: id !== null,
    queryFn: async () =>
      id === null ? null : unwrap(await client.GET("/api/jev/calls/{call_id}", { params: { path: { call_id: id } } })),
    placeholderData: keepPreviousData,
  });
}

export function useJevJobCalls(refId: string | null, baseUrl: string | null) {
  return useQuery({
    queryKey: qk.jevJob(refId ?? "", baseUrl),
    enabled: refId !== null,
    queryFn: async () =>
      refId === null ? [] : unwrap(await client.GET("/api/jev/job-calls", { params: { query: { ref_id: refId, base_url: baseUrl } } })),
  });
}

export function useJobLanes(boards: readonly string[], enabled: boolean) {
  return useQuery({
    queryKey: ["jobs", "lanes", [...boards].sort()] as const,
    enabled: enabled && boards.length > 0,
    staleTime: 60_000,
    queryFn: async () => {
      const page = unwrap(await client.GET("/api/jobs/v2", { params: { query: { view: "all", board: [...boards], limit: 5000 } } }));
      const lanes = new Map<string, string>();
      for (const r of page.rows) lanes.set(`${r.base_url}|${r.ref_id}`, r.lane || "(none)");
      return { lanes, total: page.total, loaded: page.rows.length };
    },
  });
}

export function useJobSearch(q: string) {
  const text = q.trim();
  return useQuery({
    queryKey: ["jobs", "palette", text] as const,
    enabled: text.length >= 2,
    queryFn: async () =>
      unwrap(await client.GET("/api/jobs/v2", { params: { query: { q: text, limit: 6, sort: "anzsco_score", order: "desc" } } })),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  });
}

