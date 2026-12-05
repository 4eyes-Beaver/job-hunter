import { Link } from "@tanstack/react-router";
import { useStatusCounts } from "@/api/queries";
import type { StatusCounts } from "@/api/types";
import { STATUS_MEANING } from "@/domain/status";
import { chipTotal, statusChips } from "@/domain/statusCounts";
import { cn } from "@/lib/cn";

const chipClass = (on: boolean) =>
  cn("rounded-full border px-2.5 py-0.5 text-xs", on ? "border-selected bg-card text-ink" : "border-line text-dim hover:text-ink");
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-");

export type StatusChipsProps = {
  selected?: readonly string[];
  onPick?: (status: string | null) => void;
};

export function StatusChips(props: StatusChipsProps) {
  const counts = useStatusCounts();
  return counts.data ? <StatusChipsView counts={counts.data} {...props} /> : null;
}

export function StatusChipsView({ counts: data, selected, onPick }: StatusChipsProps & { counts: StatusCounts }) {
  const counts = { data };
  const { sum, gap } = chipTotal(data);
  const chips = statusChips(data);
  const all = (
    <span className="text-xs text-dim" data-testid="status-chips-total">
      All <span className="num text-ink">{counts.data.total}</span>
    </span>
  );
  return (
    <div role="group" aria-label="Jobs by status" data-testid="status-chips" className="flex flex-wrap items-center gap-1.5">
      {onPick ? (
        <button type="button" className={chipClass(!selected?.length)} onClick={() => onPick(null)} data-testid="status-all">
          All <span className="num">{counts.data.total}</span>
        </button>
      ) : all}
      {chips.map((c) => {
        const label = <>{c.status} <span className="num">{c.count}</span></>;
        const testid = `status-${slug(c.status)}`;
        if (!c.known) {
          return <span key={c.status} className={chipClass(false)} title="A status this UI does not know; it still counts in All" data-testid={testid}>{label}</span>;
        }
        const meaning = STATUS_MEANING[c.known];
        return onPick ? (
          <button key={c.status} type="button" title={meaning} className={chipClass(Boolean(selected?.includes(c.status)))}
            aria-pressed={Boolean(selected?.includes(c.status))} onClick={() => onPick(c.status)} data-testid={testid}>
            {label}
          </button>
        ) : (
          <Link key={c.status} to="/register" search={{ view: "all", status: c.status }} title={meaning} className={chipClass(false)} data-testid={testid}>
            {label}
          </Link>
        );
      })}
      {gap !== 0 && (
        <span role="alert" className="text-xs text-amber" data-testid="status-chips-gap">
          The statuses add up to {sum}, not {counts.data.total}. Reload; if it stays, check the database.
        </span>
      )}
    </div>
  );
}
