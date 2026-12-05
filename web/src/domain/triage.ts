import { jobId, type JobId } from "@/api/keys";
import type { BulkItem, BulkStatusResult, JobKey, Moved, Status } from "@/api/types";
import { statusLook } from "@/domain/status";

export type StatusKey = { key: string; shift: boolean; status: Status };
export type KeyGroup = "triage" | "application";

export const DECISION_KEYS: ReadonlyArray<StatusKey> = [
  { key: "a", shift: false, status: "Apply" },
  { key: "w", shift: false, status: "Watch" },
  { key: "r", shift: false, status: "Pending Review" },
  { key: "p", shift: false, status: "Passed" },
  { key: "s", shift: false, status: "Skip" },
  { key: "n", shift: false, status: "New" },
];

export const LIFECYCLE_KEYS: ReadonlyArray<StatusKey> = [
  { key: "a", shift: true, status: "Applied" },
  { key: "i", shift: false, status: "Interview" },
  { key: "r", shift: true, status: "Rejected" },
];

export const KEY_GROUPS: ReadonlyArray<{ group: KeyGroup; label: string; keys: ReadonlyArray<StatusKey> }> = [
  { group: "triage", label: "Triage", keys: DECISION_KEYS },
  { group: "application", label: "Application", keys: LIFECYCLE_KEYS },
];

export const keyLabel = (k: StatusKey): string => (k.shift ? "Shift+" : "") + k.key.toUpperCase();
export const keyId = (k: StatusKey): string => (k.shift ? "shift-" : "") + k.key;

const ALL_KEYS = [...DECISION_KEYS, ...LIFECYCLE_KEYS];
const join = (ks: ReadonlyArray<StatusKey>) => ks.map(keyLabel).join(" ");
const names = (ks: ReadonlyArray<StatusKey>) => ks.map((k) => statusLook(k.status).short).join(", ");

export const HOTKEYS: ReadonlyArray<{ keys: string; does: string }> = [
  { keys: "J / K", does: "Next / previous row (moves focus)" },
  { keys: "Enter or O", does: "Open the evidence drawer for the focused row" },
  { keys: "Shift+O", does: "Open the job ad on its board (new tab)" },
  { keys: "Esc", does: "Close the drawer, Focus mode or this overlay" },
  { keys: "X", does: "Select or clear the focused row" },
  { keys: join(DECISION_KEYS), does: `Triage: set ${names(DECISION_KEYS)}` },
  { keys: join(LIFECYCLE_KEYS), does: `Application: set ${names(LIFECYCLE_KEYS)}` },
  { keys: "U or Ctrl+Z", does: "Undo the last decision" },
  { keys: "F", does: "Focus mode: read the job description" },
  { keys: "/", does: "Search" },
  { keys: "?", does: "Show this list" },
];

export function decisionFor(key: string, shift = false): Status | null {
  const k = key.toLowerCase();
  return ALL_KEYS.find((d) => d.key === k && d.shift === shift)?.status ?? null;
}

export const isOpenAdKey = (key: string, shift: boolean): boolean => shift && key.toLowerCase() === "o";

export function adHref(link: string | null | undefined): string | null {
  if (!link) return null;
  try {
    const u = new URL(link);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

export function isTypingTarget(t: EventTarget | null): boolean {
  if (typeof HTMLElement === "undefined" || !(t instanceof HTMLElement)) return false;
  return t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName);
}

export type UndoEntry = { label: string; moved: Moved[] };

export function undoBatches(entry: UndoEntry): Array<{ status: Status; items: BulkItem[]; unlock: "none" }> {
  const by = new Map<Status, BulkItem[]>();
  for (const m of entry.moved) {
    const list = by.get(m.from_status) ?? [];
    list.push({ base_url: m.base_url, ref_id: m.ref_id, expected_status: m.to_status });
    by.set(m.from_status, list);
  }
  return [...by.entries()].map(([status, items]) => ({ status, items, unlock: "none" }));
}

export function undoNotice(label: string, results: BulkStatusResult[]): { tone: "info" | "warn"; text: string } {
  const restored = results.reduce((n, r) => n + r.updated.length, 0);
  const conflicts = results.flatMap((r) => r.conflicts ?? []);
  if (!conflicts.length) return { tone: "info", text: `Undid: ${label}. Restored ${restored}.` };
  const now = [...new Set(conflicts.map((c) => (c.status ? statusLook(c.status).short : "deleted")))].join(", ");
  const rows = conflicts.length === 1 ? "1 row was" : `${conflicts.length} rows were`;
  return {
    tone: "warn",
    text: `Undid: ${label}. Restored ${restored}. ${rows} not restored: changed since your move (now ${now}). Open the row to check it.`,
  };
}

export function lockedHint(res: Pick<BulkStatusResult, "kept_locked">, unlock: "none" | "all"): string {
  if (!res.kept_locked.length || unlock === "all") return "";
  return " Locked: press Unlock, then try again.";
}

export function pushUndo(stack: UndoEntry[], e: UndoEntry, max = 20): UndoEntry[] {
  return e.moved.length ? [...stack, e].slice(-max) : stack;
}

export function step(index: number, delta: 1 | -1, length: number): number {
  if (length === 0) return -1;
  if (index < 0) return delta === 1 ? 0 : length - 1;
  return Math.min(length - 1, Math.max(0, index + delta));
}

export const idsOf = (keys: JobKey[]): Set<JobId> => new Set(keys.map(jobId));
