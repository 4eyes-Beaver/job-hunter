import { Link } from "@tanstack/react-router";
import { useBulkStatus, useJob } from "@/api/queries";
import { jobId } from "@/api/keys";
import { errorText } from "@/api/client";
import type { JobKey } from "@/api/types";
import { Button } from "@/components/ui/button";

export function CallJobActions({ jobKey }: { jobKey: JobKey }) {
  const job = useJob(jobKey);
  const bulk = useBulkStatus();
  const status = job.data?.status ?? null;
  const res = bulk.data;
  const result = bulk.isError ? `Not moved: ${errorText(bulk.error)}`
    : !res ? null
    : res.updated.length ? "Moved to Pending review."
    : res.kept_locked.length ? `Kept: ${status ?? "this status"} is locked. Open it in the register and press Unlock.`
    : res.unchanged.length ? "Already in Pending review."
    : "Not moved: the job is not in the register.";
  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="call-job-actions">
      <Link to="/register" search={{ view: "all", job: jobId(jobKey) }} data-testid="call-open-register"
        className="rounded-md border border-line-strong px-2.5 py-1 text-sm text-ink hover:bg-card-2">Open in register</Link>
      <Button size="sm" data-testid="call-move-review"
        disabled={!job.data || status === "Pending Review" || bulk.isPending}
        onClick={() => bulk.mutate({ items: [jobKey], status: "Pending Review", unlock: "none" })}>
        Move to Pending review
      </Button>
      {status && <span className="text-xs text-dim" data-testid="call-job-status">Now: {status}</span>}
      {result && <span role="status" className="text-xs text-ink" data-testid="call-move-result">{result}</span>}
    </div>
  );
}
