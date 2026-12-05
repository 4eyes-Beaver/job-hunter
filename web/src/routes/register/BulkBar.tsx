import { Lock } from "lucide-react";
import type { JobRow, Meta, Status, Unlock } from "@/api/types";
import { Button, Kbd } from "@/components/ui/button";
import { lockOutcome, statusLook } from "@/domain/status";
import { DECISION_KEYS, keyId, keyLabel, LIFECYCLE_KEYS, type StatusKey } from "@/domain/triage";

export function keptCount(rows: JobRow[], rules: Meta | undefined, to: Status, unlock: Unlock): number {
  if (!rules) return rows.filter((r) => r.lock).length;
  return rows.filter((r) => lockOutcome(rules, r.status, to, unlock) === "kept").length;
}

export function BulkBar(props: {
  rows: JobRow[];
  meta: Meta | undefined;
  unlock: Unlock;
  pending: boolean;
  onApply: (s: Status) => void;
  onExport: () => void;
  onClear: () => void;
}) {
  const { rows, meta, unlock, pending, onApply, onExport, onClear } = props;
  if (!rows.length) return null;
  const kept = keptCount(rows, meta, "Skip", unlock);
  return (
    <div
      role="toolbar"
      aria-label="Bulk actions"
      data-testid="bulk-bar"
      className="flex flex-wrap items-center gap-2 border-t border-selected/50 bg-card px-4 py-2"
    >
      <p className="mr-2 text-sm text-ink" data-testid="bulk-summary">
        <span className="num">{rows.length}</span> selected
        {kept > 0 && (
          <span className="text-amber">
            {" "}· <Lock className="inline size-3.5 -translate-y-px" aria-hidden /> {kept} locked will be kept
          </span>
        )}
        {kept === 0 && unlock === "all" && rows.some((r) => r.lock) && <span className="text-amber"> · Unlocked for this change: locked rows will change</span>}
      </p>
      <div role="group" aria-label="Triage" data-testid="bulk-group-triage" className="flex flex-wrap items-center gap-1.5">
        <span className="text-xs font-medium text-dim">Triage</span>
        {DECISION_KEYS.filter((d) => d.status !== "New").map((d) => (
          <Button key={d.status} size="sm" disabled={pending} data-testid={`bulk-set-${keyId(d)}`} onClick={() => onApply(d.status)}>
            {statusLook(d.status).short} <Kbd>{keyLabel(d)}</Kbd>
          </Button>
        ))}
      </div>
      <div
        role="group"
        aria-label="Application"
        data-testid="bulk-group-application"
        className="flex flex-wrap items-center gap-1.5 border-l border-line pl-3"
      >
        <span className="text-xs font-medium text-dim">Application</span>
        {LIFECYCLE_KEYS.map((d) => (
          <AppButton key={d.status} d={d} kept={keptCount(rows, meta, d.status, unlock)} pending={pending} onApply={onApply} />
        ))}
      </div>
      <Button size="sm" variant="ghost" onClick={onExport} data-testid="bulk-export">Export CSV</Button>
      <Button size="sm" variant="ghost" onClick={onClear} data-testid="bulk-clear" aria-label="Clear selection">Clear</Button>
    </div>
  );
}

function AppButton({ d, kept, pending, onApply }: { d: StatusKey; kept: number; pending: boolean; onApply: (s: Status) => void }) {
  return (
    <Button
      size="sm"
      disabled={pending}
      data-testid={`bulk-set-${keyId(d)}`}
      aria-description={kept ? `${kept} locked will be kept. Press Unlock to move them.` : undefined}
      onClick={() => onApply(d.status)}
    >
      {kept > 0 && (
        <span className="inline-flex items-center text-amber" data-testid={`bulk-kept-${keyId(d)}`}>
          <Lock aria-hidden className="size-3" />
          <span className="num">{kept}</span>
        </span>
      )}
      {statusLook(d.status).short} <Kbd>{keyLabel(d)}</Kbd>
    </Button>
  );
}
