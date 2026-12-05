import type { Impact } from "@/api/types";

export type ImpactTile = { id: string; label: string; value: string; sub: string };

const pctText = (r: number | null | undefined): string => (r === null || r === undefined ? "–" : `${Math.round(r * 100)}%`);

export function last4(weeks: Impact["applications_per_week"]): { now: number; before: number } {
  const counts = weeks.map((w) => w.count);
  const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
  return { now: sum(counts.slice(-4)), before: sum(counts.slice(-8, -4)) };
}

export function trendText(now: number, before: number): string {
  if (now === before) return `same as the 4 weeks before (${before})`;
  return `${now > before ? "up" : "down"} from ${before} in the 4 weeks before`;
}

export function impactTiles(i: Impact): ImpactTile[] {
  const w = last4(i.applications_per_week);
  const a = i.jev_agreement;
  return [
    { id: "applied-4w", label: "Applications, last 4 weeks", value: String(w.now), sub: trendText(w.now, w.before) },
    { id: "reply-rate", label: "Reply rate", value: pctText(i.reply_rate), sub: `${i.replied} of ${i.applied} applications had an answer` },
    { id: "interview-rate", label: "Interview rate", value: pctText(i.interview_rate), sub: `${i.interviews} of ${i.applied} reached an interview` },
    { id: "days-to-decision", label: "Days to decision", value: i.days_to_decision_median === null ? "–" : String(i.days_to_decision_median),
      sub: i.days_to_decision_n ? `median, first seen to your move (${i.days_to_decision_n} jobs)` : "no moves by you logged yet" },
    { id: "jev-agreement", label: "JEV agrees with you", value: pctText(a.rate),
      sub: a.n ? `${a.agree} of ${a.n} · ${a.accept_but_passed} accepts you passed · ${a.reject_but_kept} rejects you kept` : "no decided jobs JEV scored yet" },
  ];
}

export function nextFollowUp(today: Date, days = 7): string {
  const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() + days);
  const two = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

export const FOLLOW_UP_STATUSES: readonly string[] = ["Applied", "Interview", "No Reply after applied"];
