import type { Status, TrackerRow } from "@/api/types";
import { checkText } from "./health";
import type { PagePath } from "./nav";
import { statusLook, STATUSES } from "./status";
import type { Tone } from "./tone";

export type DashLink = { to: PagePath; search?: Record<string, string> };
export type UnblockItem = { id: string; tone: "fail" | "warn"; title: string; text: string; action: string; link: DashLink };

export type UnblockInput = {
  lastRun: { run_id: string; state: string; error: string | null; failed_step: string | null } | null;
  failedChecks: readonly { check: string; detail: string }[];
  scorerProblems: readonly string[] | null;
  dbProblems: number;
  unscored: number;
};

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function unblockItems(i: UnblockInput): UnblockItem[] {
  const out: UnblockItem[] = [];
  const run = i.lastRun;
  if (run?.state === "failed") {
    out.push({ id: "unblock-run", tone: "fail", title: "The last run failed",
      text: [run.failed_step && `Step ${run.failed_step}.`, run.error].filter(Boolean).join(" ") || "Open the run to see the error.",
      action: "Open the run and resume", link: { to: "/runs", search: { run: run.run_id } } });
  }
  for (const c of i.failedChecks) {
    const t = checkText(c.check);
    out.push({ id: `unblock-check-${c.check}`, tone: "fail", title: `Check failed: ${t.title.toLowerCase()}`, text: c.detail || t.todo,
      action: c.check === "canary" ? "Open the canary calls" : "Open the run checks",
      link: c.check === "canary" ? { to: "/history", search: { kind: "canary" } } : { to: "/runs", search: run ? { run: run.run_id } : {} } });
  }
  if (i.scorerProblems && i.scorerProblems.length) {
    out.push({ id: "unblock-scorer", tone: "fail", title: "The scorer cannot score", text: i.scorerProblems.join(" "),
      action: "See what is missing", link: { to: "/scoring" } });
  }
  if (i.dbProblems > 0) {
    out.push({ id: "unblock-db", tone: "fail", title: plural(i.dbProblems, "database problem"), text: "The register check found a problem. Read the details above the panels.",
      action: "Open Settings", link: { to: "/settings" } });
  }
  if (i.unscored > 0) {
    out.push({ id: "unblock-new", tone: "warn", title: `${plural(i.unscored, "New job")} not scored yet`, text: "They wait for the next pack. Score only packs and scores them without a scrape.",
      action: "Score only", link: { to: "/runs", search: { new: "score" } } });
  }
  return out;
}

export function followLists(tracker: readonly TrackerRow[]): { due: TrackerRow[]; interviews: TrackerRow[] } {
  const due = tracker.filter((t) => t.status === "Applied" && t.overdue).sort((a, b) => (b.days_open ?? 0) - (a.days_open ?? 0));
  const interviews = tracker.filter((t) => t.status === "Interview");
  return { due, interviews };
}

export type StatusSegment = { status: Status; label: string; count: number; tone: Tone };

export function statusSegments(byStatus: Readonly<Record<string, number>>): StatusSegment[] {
  return STATUSES.map((s) => ({ status: s, label: statusLook(s).short, count: byStatus[s] ?? 0, tone: statusLook(s).tone }))
    .filter((s) => s.count > 0);
}

export const DECIDE_KEYS: Readonly<Record<string, Status>> = { a: "Apply", w: "Watch", p: "Passed", s: "Skip" };
