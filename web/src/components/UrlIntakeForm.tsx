import { useState } from "react";
import { errorText } from "@/api/client";
import { useIntake } from "@/api/queries";
import { intakeSummary, intakeTone, type IntakeTone } from "@/domain/intake";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/cn";

const TONE_CLASS: Record<IntakeTone, string> = {
  ok: "text-ok",
  warn: "text-amber",
  fail: "text-fail",
  quiet: "text-dim",
};

export function UrlIntakeForm() {
  const [text, setText] = useState("");
  const intake = useIntake();
  const items = intake.data?.items ?? [];

  return (
    <section aria-label="Add jobs by link" className="pos-panel p-4" data-testid="intake">
      <h2 className="panel-title mb-2">Add jobs by link</h2>
      <form
        aria-label="Add jobs by link form"
        data-testid="intake-form"
        className="flex flex-col gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          intake.mutate(text);
        }}
      >
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex min-w-72 flex-1 flex-col gap-1 text-xs text-dim">
            Job links, separated by ;
            <input
              type="text"
              value={text}
              data-testid="intake-input"
              placeholder="https://www.seek.com.au/job/…; https://www.linkedin.com/jobs/view/…"
              onChange={(e) => setText(e.target.value)}
              className="h-9 rounded-md border border-line-strong bg-bg px-2 text-sm text-ink"
            />
          </label>
          <Button type="submit" data-testid="intake-submit" disabled={!text.trim() || intake.isPending}>
            {intake.isPending ? "Fetching…" : "Fetch and score"}
          </Button>
        </div>
        <p className="text-sm text-dim" aria-live="polite" data-testid="intake-summary">
          {intake.isPending
            ? "Fetching the links…"
            : intake.data
              ? `${intakeSummary(items.map((i) => i.outcome))}${intake.data.scoring ? "" : " JEV key not set: nothing scored."}`
              : "Each link is fetched, added to the register and scored. Seek, LinkedIn, eFinancialCareers and Indeed links are read."}
        </p>
      </form>
      {intake.isError && (
        <p role="alert" className="mt-2 text-sm text-fail" data-testid="intake-error">
          Could not add the links: {errorText(intake.error)}
        </p>
      )}
      {items.length > 0 && (
        <ul className="mt-3 flex flex-col gap-1.5" data-testid="intake-results">
          {items.map((item) => (
            <li key={item.url} className="flex flex-wrap items-baseline gap-x-3 text-sm" data-testid="intake-item" data-outcome={item.outcome}>
              <span className="min-w-0 max-w-full truncate text-ink" title={item.url}>{item.url}</span>
              <span className={cn("font-medium", TONE_CLASS[intakeTone(item.outcome)])}>
                {item.recommendation ? `${item.recommendation}` : item.outcome}
                {item.status ? ` · ${item.status}` : ""}
              </span>
              {item.reason && <span className="text-dim">{item.reason}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
