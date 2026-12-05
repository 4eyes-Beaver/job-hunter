import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useState } from "react";
import { useAnalytics, usePromoteNoReply, useSetFollowUp } from "@/api/queries";
import { errorText } from "@/api/client";
import type { Bucket, Funnel, Impact, TrackerRow } from "@/api/types";
import { FOLLOW_UP_STATUSES, impactTiles, nextFollowUp } from "@/domain/impact";
import { barRows, fmtInt, fmtTick, funnelSteps } from "@/domain/metrics";
import { BarList, StatTile } from "@/components/metrics";
import { ErrorState, Loading } from "@/components/ErrorState";
import { PageHeader } from "@/components/AppShell";
import { StatusPill } from "@/components/job/StatusPill";
import { Button } from "@/components/ui/button";
import { notify } from "@/lib/notices";
import { cn } from "@/lib/cn";

function Chart({ title, data, name, testid }: { title: string; data: Bucket[]; name: string; testid?: string }) {
  const rows = data.slice(-12);
  return (
    <figure className="pos-panel p-4" aria-label={title} data-testid={testid}>
      <figcaption className="panel-title mb-3">{title}</figcaption>
      <div style={{ height: 220 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ left: 0, right: 8, top: 8 }}>
            <CartesianGrid stroke="var(--line)" strokeOpacity={0.6} vertical={false} />
            <XAxis dataKey="key" interval={0} tickLine={false} tick={{ fill: "var(--dim)", fontSize: 11 }} stroke="var(--line)" />
            <YAxis width={40} tickLine={false} axisLine={false} allowDecimals={false} tickFormatter={fmtTick}
              tick={{ fill: "var(--dim)", fontSize: 11 }} />
            <Tooltip
              cursor={{ fill: "var(--row-hover)" }}
              formatter={(v) => [fmtInt(Number(v)), name]}
              contentStyle={{ background: "var(--card-2)", border: "1px solid var(--line)", borderRadius: 8, color: "var(--ink)", fontSize: 12 }}
            />
            <Bar dataKey="n" name={name} fill="var(--bar)" maxBarSize={36} radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>{title}</caption>
        <tbody>{rows.map((b) => <tr key={b.key}><th>{b.key}</th><td>{b.n}</td></tr>)}</tbody>
      </table>
    </figure>
  );
}

function FunnelSection({ funnel }: { funnel: Funnel }) {
  return (
    <section aria-label="Funnel" data-testid="funnel" className="space-y-3">
      <h2 className="panel-title">Pipeline funnel</h2>
      <ol className="grid grid-cols-5 gap-3">
        {funnelSteps(funnel).map((s) => (
          <li key={s.id} className="relative rounded-lg border border-line-strong bg-card p-3" data-testid={`funnel-${s.id}`}>
            <p className="text-xs font-medium tracking-wide text-dim uppercase">{s.label}</p>
            <p className="display-num mt-1 text-2xl font-semibold text-ink tabular-nums">{s.value}</p>
            <p className="mt-1 text-xs text-dim" title={s.convTitle ?? undefined}>
              {s.conv === null ? "Start of the funnel" : <><span className="num text-ink">{s.conv}</span> of the step before</>}
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}

function ImpactSection({ impact }: { impact: Impact }) {
  const weeks = impact.applications_per_week.map((w) => ({ key: w.week.slice(5), n: w.count }));
  return (
    <section aria-label="Impact" data-testid="impact" className="space-y-3">
      <h2 className="panel-title">Is the search working?</h2>
      <div className="grid grid-cols-5 gap-3">
        {impactTiles(impact).map((t) => (
          <StatTile key={t.id} testid={`impact-${t.id}`} label={t.label} value={t.value} sub={t.sub} />
        ))}
      </div>
      <Chart title="Applications per week (week starting, last 12 weeks)" data={weeks} name="Applications" testid="chart-weekly" />
    </section>
  );
}

function FollowUpCell({ t }: { t: TrackerRow }) {
  const save = useSetFollowUp();
  const [note, setNote] = useState(t.follow_up_note ?? "");
  if (!FOLLOW_UP_STATUSES.includes(t.status)) return <span className="text-xs text-dim">–</span>;
  const key = { base_url: t.base_url, ref_id: t.ref_id };
  const send = (body: { follow_up_on: string | null; note: string; followed_up?: boolean }, done?: string) =>
    save.mutate({ ...key, ...body, followed_up: body.followed_up ?? false }, {
      onSuccess: () => done && notify({ tone: "info", text: done }),
      onError: (e) => notify({ tone: "error", text: errorText(e) }),
    });
  return (
    <div className="flex flex-wrap items-center gap-1.5 py-1" data-testid="tracker-follow-up">
      <input type="date" aria-label={`Next follow-up for ${t.title}`} data-testid="tracker-follow-up-on" value={t.follow_up_on ?? ""}
        className="h-7 rounded-md border border-line-strong bg-bg px-1.5 text-xs text-ink"
        onChange={(e) => send({ follow_up_on: e.target.value || null, note })} />
      <input aria-label={`Follow-up note for ${t.title}`} data-testid="tracker-follow-up-note" value={note} maxLength={500} placeholder="Note"
        className="h-7 w-36 rounded-md border border-line-strong bg-bg px-1.5 text-xs text-ink placeholder:text-dim"
        onChange={(e) => setNote(e.target.value)}
        onBlur={() => { if (note !== (t.follow_up_note ?? "")) send({ follow_up_on: t.follow_up_on ?? null, note }); }} />
      <Button size="sm" data-testid="tracker-followed-up" disabled={save.isPending}
        onClick={() => { const next = nextFollowUp(new Date()); send({ follow_up_on: next, note, followed_up: true }, `Follow-up recorded. Next one ${next}.`); }}>
        Followed up
      </Button>
      {t.followed_up_at && <span className="text-xs text-dim" data-testid="tracker-followed-up-at">last {new Date(t.followed_up_at).toLocaleDateString("en-AU")}</span>}
    </div>
  );
}

export function AnalyticsPage() {
  const [days, setDays] = useState<number | null>(null);
  const q = useAnalytics(days);
  const promote = usePromoteNoReply();
  const a = q.data;
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Analytics" sub="Counts across the register, and your applications.">
        <label className="flex items-center gap-2 text-sm text-dim">
          First seen
          <select aria-label="First seen within" value={days ?? ""} onChange={(e) => setDays(e.target.value ? Number(e.target.value) : null)} className="h-8 rounded-md border border-line-strong bg-card px-2 text-ink" data-testid="analytics-days">
            <option value="">any time</option>
            <option value="7">last 7 days</option>
            <option value="30">last 30 days</option>
            <option value="90">last 90 days</option>
          </select>
        </label>
      </PageHeader>
      <div className="min-h-0 flex-1 space-y-4 overflow-auto p-6">
        {q.isError && <ErrorState error={q.error} retry={() => void q.refetch()} />}
        {q.isPending && <Loading what="analytics" />}
        {a && (
          <>
            <FunnelSection funnel={a.funnel} />
            <ImpactSection impact={a.impact} />
            <section aria-label="Register mix" className="space-y-3">
              <h2 className="panel-title">Register mix</h2>
              <div className="grid grid-cols-2 gap-4">
                <BarList title="By status" rows={barRows(a.by_status)} testid="mix-status" />
                <BarList title="By board" rows={barRows(a.by_board)} testid="mix-board" />
                <BarList title="By lane" rows={barRows(a.by_lane)} testid="mix-lane" />
                <Chart title="First seen by month" data={a.by_month} name="Jobs first seen" testid="chart-month" />
              </div>
            </section>
            <section className="pos-panel" aria-label="Applications">
              <header className="flex items-center gap-3 border-b border-line px-4 py-2">
                <h2 className="panel-title">Applications</h2>
                <span className="text-xs text-dim">{fmtInt(a.live)} live · overdue first</span>
                <Button
                  size="sm"
                  className="ml-auto"
                  data-testid="promote-no-reply"
                  disabled={promote.isPending || a.no_reply_due === 0}
                  onClick={() =>
                    promote.mutate(undefined, {
                      onSuccess: (r) => notify({ tone: "info", text: `Moved ${r.promoted} to No reply after applied.` }),
                      onError: (e) => notify({ tone: "error", text: errorText(e) }),
                    })
                  }
                >
                  Move {a.no_reply_due} overdue to No reply
                </Button>
              </header>
              <table className="w-full text-sm" data-testid="tracker">
                <thead>
                  <tr className="text-left text-xs text-dim">
                    <th className="px-4 py-1.5 font-medium">Role</th><th className="font-medium">Status</th><th className="text-right font-medium">Days open</th>
                    <th className="pl-4 font-medium">Applied</th><th className="font-medium">Follow-up</th><th className="pl-2 font-medium">Next follow-up</th>
                  </tr>
                </thead>
                <tbody>
                  {a.tracker.map((t) => (
                    <tr key={t.base_url + t.ref_id} className="border-t border-line">
                      <td className="px-4 py-1.5"><a href={t.link} target="_blank" rel="noreferrer" className="text-ink hover:underline">{t.title}</a><p className="text-xs text-dim">{t.company}</p></td>
                      <td><StatusPill status={t.status} /></td>
                      <td className="num text-right text-ink">{t.days_open ?? "–"}</td>
                      <td className="pl-4 text-xs text-dim">{t.applied_at ? new Date(t.applied_at).toLocaleDateString("en-AU") : "–"} {t.stamp === "estimated" && "(estimated)"}</td>
                      <td className={cn("text-xs", t.follow_up.startsWith("overdue") ? "font-semibold text-amber" : t.follow_up.startsWith("check") ? "text-amber" : "text-dim")}>
                        {t.follow_up.startsWith("overdue") && <span aria-hidden>⚠ </span>}{t.follow_up}
                      </td>
                      <td className="pl-2"><FollowUpCell t={t} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
