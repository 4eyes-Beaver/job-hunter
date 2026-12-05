import type { HistoryEvent, Lock, Meta, Status, Unlock } from "@/api/types";

export const STATUSES = [
  "New", "Watch", "Apply", "In queue", "Skip", "Pending Review", "Passed",
  "Applied", "Interview", "Rejected", "No Reply after applied", "Likely Auto-Filtered",
] as const satisfies readonly Status[];

export const APPLICATION_STATUSES: readonly Status[] = ["Applied", "Interview", "Rejected", "No Reply after applied", "Likely Auto-Filtered"];
export const showsAppliedDate = (s: Status): boolean => APPLICATION_STATUSES.includes(s);

export const appliedDate = (iso: string): string =>
  new Date(iso).toLocaleDateString("en-AU", { day: "numeric", month: "short", year: "numeric" });
export const appliedDateShort = (iso: string, now = new Date()): string => {
  const d = new Date(iso);
  return d.toLocaleDateString("en-AU", { day: "numeric", month: "short", ...(d.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }) });
};

import type { Tone } from "./tone";
export type { Tone } from "./tone";

export function statusLook(s: Status): { glyph: string; tone: Tone; short: string } {
  switch (s) {
    case "New": return { glyph: "○", tone: "info", short: "New" };
    case "Watch": return { glyph: "◔", tone: "violet", short: "Watch" };
    case "Apply": return { glyph: "▲", tone: "ok", short: "Apply" };
    case "In queue": return { glyph: "☰", tone: "info", short: "In queue" };
    case "Skip": return { glyph: "↷", tone: "quiet", short: "Skip" };
    case "Pending Review": return { glyph: "◐", tone: "warn", short: "Pending review" };
    case "Passed": return { glyph: "⊘", tone: "neutral", short: "Passed" };
    case "Applied": return { glyph: "✓", tone: "ok", short: "Applied" };
    case "Interview": return { glyph: "★", tone: "gold", short: "Interview" };
    case "Rejected": return { glyph: "✕", tone: "neutral", short: "Rejected" };
    case "No Reply after applied": return { glyph: "⌛", tone: "warn", short: "No reply" };
    case "Likely Auto-Filtered": return { glyph: "⊖", tone: "quiet", short: "Auto-filtered" };
  }
}

export const STATUS_MEANING: Record<Status, string> = {
  New: "Found by a scrape, not scored yet.",
  Watch: "Your quick call: keep an eye on it.",
  Apply: "Your quick call: apply to it.",
  "In queue": "Waits in the apply desk. Claude Code writes the CV, letter and note. Runs cannot move it.",
  Skip: "Skipped by JEV (score 0, decision reject) or by your Skip action (S).",
  "Pending Review": "JEV kept it (score above 0). It waits for your review.",
  Passed: "You passed on it after a manual review. Only you set Passed.",
  Applied: "You sent an application. Stamps the applied date.",
  Interview: "The employer invited you to an interview.",
  Rejected: "The employer rejected your application. Only you set Rejected.",
  "No Reply after applied": "Applied and no answer after the wait (14 days).",
  "Likely Auto-Filtered": "Applied over 30 days ago with no answer. Follow-up reminders stop.",
};

export function writerLabel(by: HistoryEvent["by"]): string | null {
  switch (by) {
    case "user": return "by you";
    case "jev": return "by JEV";
    case "import": return "by a score import";
    case "system": return "by the system";
    default: return null;
  }
}

export function lockText(lock: Lock): string {
  switch (lock) {
    case "protected":
      return "Locked: protected status. Only forward moves (Passed → Applied, Applied → Interview or Rejected) pass without Unlock.";
    case "reviewed":
      return "Pending review or In queue: your triage (Apply, Watch, Passed, Skip, Applied) moves it in one step. Runs and imports cannot move it. Scores still land.";
  }
}

export type MetaRules = Pick<Meta, "protected" | "semi_protected" | "allowed_forward" | "user_forward">;

export function lockOutcome(
  rules: MetaRules,
  from: Status,
  to: Status,
  unlock: Unlock,
): "unchanged" | "moves" | "kept" {
  if (from === to) return "unchanged";
  if (unlock === "all") return "moves";
  if (rules.protected.includes(from)) {
    return (rules.allowed_forward[from] ?? []).includes(to) ? "moves" : "kept";
  }
  if (rules.semi_protected.includes(from)) return (rules.user_forward[from] ?? []).includes(to) ? "moves" : "kept";
  return "moves";
}

export function unlockScope(unlockOn: boolean): Unlock {
  return unlockOn ? "all" : "none";
}

export interface UnlockLatch {
  readonly on: boolean;
  set(on: boolean): void;
  take(): Unlock;
}

export function unlockLatch(onChange: (on: boolean) => void): UnlockLatch {
  let on = false;
  const set = (next: boolean) => {
    on = next;
    onChange(next);
  };
  return {
    get on() {
      return on;
    },
    set,
    take() {
      const scope = unlockScope(on);
      if (on) set(false);
      return scope;
    },
  };
}
