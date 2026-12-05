import type { FlagKind } from "./filters";

export type QueueId = "decide" | "unblock" | "follow_up";

export type TodayLink =
  | { to: "/register"; search: { view?: string; status?: string; tier?: string; flag?: FlagKind; sort?: string; order?: string } }
  | { to: "/runs" | "/scoring" | "/" };

export type TodayLine = { id: string; count: number; text: string; link: TodayLink };
export type TodayQueue = { id: QueueId; title: string; lines: TodayLine[] };

export type TodayInput = {
  work: { decide: number; decide_borderline: number; triage: number; follow_up: number; interview: number; follow_up_after_days: number } | null;
  lastRunFailed: boolean;
  scorerBlocked: boolean;
  dbProblems: number;
};

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function todayQueues(i: TodayInput): TodayQueue[] {
  const w = i.work;
  const decide: TodayLine[] = !w ? [] : [
    { id: "decide-review", count: w.decide, text: `${plural(w.decide, "job")} in Pending review`,
      link: { to: "/register", search: { view: "all", status: "Pending Review", sort: "tier" } } },
    { id: "decide-borderline", count: w.decide_borderline, text: `${w.decide_borderline} of them borderline (near the threshold)`,
      link: { to: "/register", search: { view: "all", status: "Pending Review", flag: "near_threshold" } } },
  ];
  const unblock: TodayLine[] = [
    { id: "unblock-run", count: i.lastRunFailed ? 1 : 0, text: "The last run failed: open it and press Resume run", link: { to: "/runs" } },
    { id: "unblock-scorer", count: i.scorerBlocked ? 1 : 0, text: "The scorer cannot score: see what is missing", link: { to: "/scoring" } },
    { id: "unblock-db", count: i.dbProblems, text: `${plural(i.dbProblems, "database problem")}: see Details above`, link: { to: "/" } },
    ...(w ? [{ id: "unblock-new", count: w.triage, text: `${plural(w.triage, "New job")} not scored yet: Score only`, link: { to: "/runs" } } satisfies TodayLine] : []),
  ];
  const follow: TodayLine[] = !w ? [] : [
    { id: "follow-applied", count: w.follow_up, text: `${plural(w.follow_up, "application")} with no reply after ${w.follow_up_after_days}+ days`,
      link: { to: "/register", search: { view: "all", status: "Applied", sort: "applied_at", order: "asc" } } },
    { id: "follow-interview", count: w.interview, text: `${plural(w.interview, "interview")} to prepare`,
      link: { to: "/register", search: { view: "all", status: "Interview" } } },
  ];
  return [
    { id: "decide", title: "Decide", lines: decide.filter((l) => l.count > 0) },
    { id: "unblock", title: "Unblock", lines: unblock.filter((l) => l.count > 0) },
    { id: "follow_up", title: "Follow up", lines: follow.filter((l) => l.count > 0) },
  ];
}

export const nothingToday = (qs: readonly TodayQueue[]): boolean => qs.every((q) => q.lines.length === 0);
