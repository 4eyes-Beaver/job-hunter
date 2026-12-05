import {
  flexRender, getCoreRowModel, useReactTable, type ColumnDef, type VisibilityState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp } from "lucide-react";
import { useMemo } from "react";
import { jobId, type JobId } from "@/api/keys";
import type { JobRow, SortKey } from "@/api/types";
import { ScoreCell } from "@/components/job/Score";
import { LockBadge, StatusPill, TierChip } from "@/components/job/StatusPill";
import { decisionWord } from "@/domain/jev";
import { flagLabel } from "@/domain/health";
import { appliedDateShort, showsAppliedDate } from "@/domain/status";
import type { Order } from "@/domain/filters";
import { ALL_COLUMNS, type ColumnId, type Density } from "@/lib/settings";
import { cn } from "@/lib/cn";
import { shortReason } from "@/domain/why";

export const COLUMN_LABEL: Record<ColumnId, string> = {
  status: "Status", tier: "Tier", anzsco: "ANZSCO", fit: "Fit", jev: "JEV", role: "Role", why: "Why",
  board: "Board", lane: "Lane", location: "Location", first_seen: "First seen",
};

const SORT_OF: Partial<Record<ColumnId, SortKey>> = {
  status: "status", tier: "tier", anzsco: "anzsco_score", fit: "fit_score", jev: "jev_decision",
  role: "title", board: "cluster", lane: "lane", first_seen: "first_seen_at",
};

export const LOW_VALUE: readonly ColumnId[] = ["why", "board", "lane", "location", "first_seen"];

const shortDate = (iso: string) => new Date(iso).toLocaleDateString("en-AU", { day: "2-digit", month: "short" });

function Jev({ d }: { d: JobRow["jev_decision"] }) {
  const reject = d === "reject";
  return (
    <span className={cn("text-xs whitespace-nowrap", d === "accept" || reject ? "text-ink" : "text-dim")}>
      <span aria-hidden className="mr-1">{reject ? "✕" : d === "accept" ? "✓" : "·"}</span>
      {decisionWord(d)}
    </span>
  );
}

function columns(): ColumnDef<JobRow>[] {
  const all: Record<ColumnId, ColumnDef<JobRow>> = {
    status: {
      id: "status",
      cell: ({ row }) => (
        <span className="inline-flex items-center gap-1.5">
          <StatusPill status={row.original.status} />
          {row.original.lock && <LockBadge lock={row.original.lock} />}
          {row.original.applied_at && showsAppliedDate(row.original.status) && (
            <span className="num text-xs whitespace-nowrap text-dim" data-testid="row-applied-at" title={`Applied ${row.original.applied_at}`}>
              {appliedDateShort(row.original.applied_at)}
            </span>
          )}
        </span>
      ),
    },
    tier: { id: "tier", cell: ({ row }) => <TierChip anzsco={row.original.anzsco_score} fit={row.original.fit_score} /> },
    anzsco: { id: "anzsco", cell: ({ row }) => <ScoreCell value={row.original.anzsco_score} label="ANZSCO" /> },
    fit: { id: "fit", cell: ({ row }) => <ScoreCell value={row.original.fit_score} label="Fit" /> },
    jev: {
      id: "jev",
      cell: ({ row }) => (
        <span className="inline-flex flex-col items-start gap-0.5">
          <Jev d={row.original.jev_decision} />
          {row.original.flags[0] && (
            <span data-testid="job-flag-badge" title={row.original.flags.map((f) => `${flagLabel(f.flag)}: ${f.detail}`).join("\n")}
              aria-label={`Check scoring: ${row.original.flags.map((f) => flagLabel(f.flag)).join(", ")}`}
              className="rounded border border-amber/60 px-1 text-[11px] whitespace-nowrap text-amber">
              <span aria-hidden>▲ </span>{row.original.flags.length > 1 ? `Check scoring (${row.original.flags.length})` : "Check scoring"}
            </span>
          )}
        </span>
      ),
    },
    role: {
      id: "role",
      cell: ({ row }) => (
        <div className="min-w-0">
          <p className="line-clamp-2 text-sm font-medium text-ink">{row.original.title}</p>
          <p className="truncate text-xs text-dim">
            {row.original.company}
            {row.original.is_financial_services && <span className="ml-1.5 rounded border border-line px-1 text-dim" title="Financial services employer">FS</span>}
          </p>
        </div>
      ),
    },
    why: {
      id: "why",
      cell: ({ row }) => {
        const why = shortReason(row.original.jev_reason, 48);
        return why
          ? <span className="line-clamp-2 text-xs text-dim" title={row.original.jev_reason ?? ""} data-testid="row-why">{why}</span>
          : <span className="text-xs text-dim">–</span>;
      },
    },
    board: { id: "board", cell: ({ row }) => <span className="text-sm text-dim">{row.original.cluster}</span> },
    lane: { id: "lane", cell: ({ row }) => <span className="text-sm text-dim">{row.original.lane ?? "–"}</span> },
    location: { id: "location", cell: ({ row }) => <span className="line-clamp-1 text-sm text-dim">{row.original.location}</span> },
    first_seen: { id: "first_seen", cell: ({ row }) => <span className="num text-xs text-dim">{shortDate(row.original.first_seen_at)}</span> },
  };
  return ALL_COLUMNS.map((c) => all[c]);
}

const WIDTH: Record<ColumnId, string> = {
  status: "w-44", tier: "w-28", anzsco: "w-28", fit: "w-28", jev: "w-32", role: "min-w-64", board: "w-32",
  lane: "w-40", location: "w-40", first_seen: "w-24", why: "w-56",
};
const RIGHT: readonly ColumnId[] = ["anzsco", "fit"];

export function Grid(props: {
  rows: JobRow[];
  visible: ColumnId[];
  density: Density;
  sort: SortKey;
  order: Order;
  onSort: (k: SortKey) => void;
  selected: ReadonlySet<JobId>;
  onToggle: (row: JobRow) => void;
  onToggleAll: (on: boolean) => void;
  focusIndex: number;
  onFocusIndex: (i: number) => void;
  openId: JobId | null;
  onOpen: (row: JobRow) => void;
  rowRef: (i: number, el: HTMLTableRowElement | null) => void;
  total: number;
  offset: number;
}) {
  const { rows, visible, density, sort, order, onSort, selected, onToggle, onToggleAll, focusIndex, onFocusIndex, openId, onOpen, rowRef } = props;
  const cols = useMemo(columns, []);
  const visibility: VisibilityState = Object.fromEntries(ALL_COLUMNS.map((c) => [c, visible.includes(c)]));
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data: rows,
    columns: cols,
    state: { columnVisibility: visibility },
    getCoreRowModel: getCoreRowModel(),
    manualSorting: true,
    manualPagination: true,
    getRowId: (r) => jobId(r),
  });
  const allOn = rows.length > 0 && rows.every((r) => selected.has(jobId(r)));
  const someOn = rows.some((r) => selected.has(jobId(r)));
  const pad = density === "compact" ? "py-1" : "py-2.5";

  return (
    <table
      className="w-full table-fixed border-separate border-spacing-0 text-left"
      aria-label="Job register"
      aria-rowcount={props.total + 1}
      data-testid="register-grid"
    >
      <thead className="sticky top-0 z-10 bg-panel">
        <tr>
          <th className="w-10 border-b border-line px-3 py-2">
            <input
              type="checkbox"
              aria-label="Select all rows on this page"
              data-testid="select-page"
              checked={allOn}
              ref={(el) => {
                if (el) el.indeterminate = !allOn && someOn;
              }}
              onChange={(e) => onToggleAll(e.target.checked)}
              className="size-4 accent-(--action)"
            />
          </th>
          {table.getVisibleLeafColumns().map((c) => {
            const id = ALL_COLUMNS.find((x) => x === c.id);
            if (!id) return null;
            const key = SORT_OF[id];
            const active = key === sort;
            return (
              <th
                key={id}
                scope="col"
                aria-sort={active ? (order === "asc" ? "ascending" : "descending") : "none"}
                className={cn("border-b border-line px-3 py-2 text-xs font-medium text-dim", WIDTH[id], RIGHT.includes(id) && "text-right")}
              >
                {key ? (
                  <button
                    type="button"
                    data-testid={`sort-${id}`}
                    onClick={() => onSort(key)}
                    className={cn("inline-flex items-center gap-1 hover:text-ink", active && "text-ink")}
                  >
                    {COLUMN_LABEL[id]}
                    {active && (order === "asc" ? <ArrowUp className="size-3" aria-hidden /> : <ArrowDown className="size-3" aria-hidden />)}
                  </button>
                ) : (
                  COLUMN_LABEL[id]
                )}
              </th>
            );
          })}
        </tr>
      </thead>
      <tbody>
        {table.getRowModel().rows.map((r, i) => {
          const id = jobId(r.original);
          const isSel = selected.has(id);
          const isOpen = openId === id;
          return (
            <tr
              key={r.id}
              ref={(el) => rowRef(i, el)}
              tabIndex={i === focusIndex || (focusIndex < 0 && i === 0) ? 0 : -1}
              aria-rowindex={props.offset + i + 2}
              aria-selected={isSel}
              aria-current={isOpen ? "true" : undefined}
              data-testid="register-row"
              data-base={r.original.base_url}
              data-ref={r.original.ref_id}
              data-status={r.original.status}
              onFocus={() => onFocusIndex(i)}
              onClick={() => onOpen(r.original)}
              className={cn(
                "cursor-pointer hover:bg-row-hover",
                isSel && "bg-row-selected",
                isOpen && "bg-row-selected shadow-[inset_3px_0_0_var(--selected)]",
              )}
            >
              <td className={cn("border-b border-line px-3", pad)} onClick={(e) => e.stopPropagation()}>
                <input
                  type="checkbox"
                  aria-label={`Select ${r.original.title}`}
                  checked={isSel}
                  onChange={() => onToggle(r.original)}
                  className="size-4 accent-(--action)"
                />
              </td>
              {r.getVisibleCells().map((cell) => {
                const cid = ALL_COLUMNS.find((x) => x === cell.column.id);
                return (
                  <td key={cell.id} className={cn("border-b border-line px-3 align-middle", pad, cid && RIGHT.includes(cid) && "text-right")}>
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                );
              })}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
