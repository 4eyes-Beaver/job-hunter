import type { Status, StatusCounts } from "@/api/types";
import { STATUSES } from "./status";

export type StatusChip = { status: string; count: number; known: Status | null };

const known = (s: string): Status | null => STATUSES.find((x) => x === s) ?? null;

export function statusChips(c: StatusCounts): StatusChip[] {
  const rank = (s: string) => {
    const i = STATUSES.findIndex((x) => x === s);
    return i < 0 ? STATUSES.length : i;
  };
  return [...c.statuses]
    .sort((a, b) => rank(a.status) - rank(b.status) || a.status.localeCompare(b.status))
    .map((x) => ({ status: x.status, count: x.count, known: known(x.status) }));
}

export function chipTotal(c: StatusCounts): { sum: number; gap: number } {
  const sum = c.statuses.reduce((n, x) => n + x.count, 0);
  return { sum, gap: c.total - sum };
}
