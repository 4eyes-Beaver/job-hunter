import { useIntegrity } from "@/api/queries";
import { checkText, needsAttention } from "@/domain/health";
import { CheckList } from "./health";
import { cn } from "@/lib/cn";

export function IntegrityAlert() {
  const q = useIntegrity();
  const bad = needsAttention(q.data?.checks ?? []);
  if (!bad.length) return null;
  const fail = bad.some((c) => c.severity === "fail");
  const first = bad[0];
  const more = bad.length - 1;
  return (
    <section role="status" aria-label="Database problems" data-testid="integrity-alert" data-health={fail ? "fail" : "warn"}
      className={cn("rounded-lg border px-4 py-2.5", fail ? "border-fail/60" : "border-amber/60")}>
      <details>
        <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 text-sm" data-testid="integrity-details">
          <span aria-hidden className={fail ? "text-fail" : "text-amber"}>{fail ? "✕" : "▲"}</span>
          <span className="font-medium text-ink">{fail ? "Database problem" : "Check the job database"}:</span>
          <span className="text-dim" data-testid="integrity-first">{first ? checkText(first.check).title : ""}{more > 0 ? ` and ${more} more` : ""}</span>
          <span className="ml-auto text-xs text-ink underline underline-offset-2">Details</span>
        </summary>
        <div className="mt-3"><CheckList checks={bad} /></div>
      </details>
    </section>
  );
}
