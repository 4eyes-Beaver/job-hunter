import { X } from "lucide-react";
import { dismiss, useNotices } from "@/lib/notices";
import { cn } from "@/lib/cn";

export function Notices() {
  const notices = useNotices();
  return (
    <div className="pointer-events-none fixed right-4 bottom-14 z-50 flex w-96 flex-col gap-2" aria-live="polite">
      {notices.map((n) => (
        <div
          key={n.id}
          data-testid="notice"
          role={n.tone === "error" ? "alert" : "status"}
          className={cn(
            "pointer-events-auto flex items-start gap-3 rounded-lg border bg-card-2 p-3 text-sm shadow-(--shadow)",
            n.tone === "warn" ? "border-amber/60" : n.tone === "error" ? "border-fail/60" : "border-line",
          )}
        >
          <span aria-hidden className={n.tone === "warn" ? "text-amber" : n.tone === "error" ? "text-fail" : "text-dim"}>
            {n.tone === "info" ? "ℹ" : "⚠"}
          </span>
          <p className="flex-1 text-ink">{n.text}</p>
          {n.action && (
            <button
              type="button"
              data-testid="notice-action"
              className="font-medium text-action underline-offset-2 hover:underline"
              onClick={() => {
                n.action?.run();
                dismiss(n.id);
              }}
            >
              {n.action.label}
            </button>
          )}
          <button type="button" aria-label="Dismiss notice" onClick={() => dismiss(n.id)} className="text-dim hover:text-ink">
            <X className="size-4" aria-hidden />
          </button>
        </div>
      ))}
    </div>
  );
}
