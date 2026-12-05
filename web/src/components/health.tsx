import { Link } from "@tanstack/react-router";
import type { RunCheck } from "@/api/types";
import { historyLinkFor } from "@/domain/history";
import { checkText, healthLook, runHealthLook } from "@/domain/health";
import { TONE_BORDER, TONE_TEXT } from "@/domain/tone";
import type { Severity } from "@/api/types";
import { cn } from "@/lib/cn";


export function HealthBadge({ health, state, checks, testid }: {
  health: Severity | null | undefined; state?: string | null; checks?: readonly RunCheck[]; testid?: string;
}) {
  const look = runHealthLook({ state, health, checks });
  return (
    <span data-testid={testid} data-health={health ?? "none"} data-look={look.text}
      className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs", TONE_BORDER[look.tone], TONE_TEXT[look.tone])}>
      <span aria-hidden>{look.glyph}</span> {look.text}
    </span>
  );
}

export function CheckList({ checks, runId }: { checks: readonly RunCheck[]; runId?: string }) {
  return (
    <ul className="space-y-2" data-testid="health-list">
      {checks.map((c) => {
        const t = checkText(c.check);
        const look = healthLook(c.severity);
        return (
          <li key={c.check} data-testid="health-item" data-check={c.check} data-severity={c.severity}
            className={cn("rounded-md border p-2.5 text-sm", TONE_BORDER[look.tone])}>
            <p className="flex items-center gap-2">
              <span aria-hidden className={TONE_TEXT[look.tone]}>{look.glyph}</span>
              <span className="font-medium text-ink">{t.title}</span>
              <span className={cn("text-xs", TONE_TEXT[look.tone])}>{c.severity === "fail" ? "failed" : c.severity === "warn" ? "warning" : "ok"}</span>
              {c.threshold && <span className="num ml-auto text-xs text-dim">limit {c.threshold}</span>}
            </p>
            <p className="mt-1 text-dim">{c.detail}</p>
            {c.severity !== "ok" && t.todo && <p className="mt-1 text-xs text-ink">What to do: {t.todo}</p>}
            {runId && <HistoryLink check={c.check} runId={runId} />}
          </li>
        );
      })}
    </ul>
  );
}

function HistoryLink({ check, runId }: { check: string; runId: string }) {
  const search = historyLinkFor(check, runId);
  if (!search) return null;
  return (
    <Link to="/history" search={search} data-testid="check-history-link"
      className="mt-1 inline-block text-xs text-action underline-offset-2 hover:underline">
      Open in JEV history →
    </Link>
  );
}
