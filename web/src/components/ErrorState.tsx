import { AlertTriangle } from "lucide-react";
import { errorText } from "@/api/client";
import { Button } from "@/components/ui/button";

export function ErrorState({ error, retry, title = "Something went wrong" }: { error: unknown; retry?: () => void; title?: string }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-lg border border-fail/50 bg-fail/5 p-4">
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-fail" aria-hidden />
      <div className="flex-1">
        <p className="text-sm font-medium text-ink">{title}</p>
        <p className="mt-1 text-sm text-dim">{errorText(error)}</p>
      </div>
      {retry && <Button size="sm" onClick={retry} data-testid="error-retry">Retry</Button>}
    </div>
  );
}

export function Loading({ what }: { what: string }) {
  return <p className="p-4 text-sm text-dim" role="status">Loading {what}…</p>;
}
