import type { PackPreview } from "@/api/types";
import { previewText, SCORABLE } from "@/domain/runs";
import { Button } from "@/components/ui/button";

export interface ScoreOnlyFormProps {
  statuses: readonly string[];
  onStatuses: (next: string[]) => void;
  maxJobs: number;
  onMaxJobs: (n: number) => void;
  preview: PackPreview | undefined;
  previewError: string | null;
  blocked: "live" | "down" | "starting" | null;
  onStart: () => void;
}

export function ScoreOnlyForm({ statuses, onStatuses, maxJobs, onMaxJobs, preview, previewError, blocked, onStart }: ScoreOnlyFormProps) {
  const nothing = !statuses.length || preview?.to_pack === 0;
  return (
    <form
      aria-label="Score only"
      data-testid="score-only-form"
      className="flex flex-wrap items-end gap-4 pos-panel p-4"
      onSubmit={(e) => {
        e.preventDefault();
        onStart();
      }}
    >
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1 text-xs text-dim">Score these statuses</legend>
        <div className="flex gap-3">
          {SCORABLE.map((s) => (
            <label key={s} className="inline-flex items-center gap-1.5 text-sm text-ink">
              <input
                type="checkbox"
                className="size-4 accent-(--action)"
                checked={statuses.includes(s)}
                data-testid={`score-only-status-${s}`}
                onChange={(e) => onStatuses(e.target.checked ? [...statuses, s] : statuses.filter((x) => x !== s))}
              />
              {s}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="flex flex-col gap-1 text-xs text-dim">
        Max jobs (0 = all)
        <input
          type="number"
          min={0}
          value={maxJobs}
          data-testid="score-only-max-jobs"
          onChange={(e) => onMaxJobs(Math.max(0, Number(e.target.value) || 0))}
          className="h-8 w-24 rounded-md border border-line-strong bg-bg px-2 text-sm text-ink"
        />
      </label>
      <Button type="submit" size="lg" disabled={blocked !== null || nothing || !preview} data-testid="score-only-start">
        {blocked === "starting" ? "Starting…" : blocked === "live" ? "A run is live" : "Score only (no scrape)"}
      </Button>
      <p className="w-full text-sm text-dim" data-testid="score-only-preview" aria-live="polite">
        {!statuses.length ? "Pick at least one status." : previewError ? `Could not count: ${previewError}` : preview ? previewText(preview) : "Counting…"}
        {" "}No scrape: the run packs these rows, scores them with JEV, imports the scores and archives the pack.
      </p>
    </form>
  );
}
