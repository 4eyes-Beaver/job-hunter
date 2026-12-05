import { useCallback, useRef, useState } from "react";
import { useBulkStatus } from "@/api/queries";
import { errorText } from "@/api/client";
import type { BulkStatusResult, JobKey, Status, Unlock } from "@/api/types";
import { statusLook } from "@/domain/status";
import { lockedHint, pushUndo, undoBatches, undoNotice, type UndoEntry } from "@/domain/triage";
import { notify } from "@/lib/notices";
import { addDecided } from "@/lib/today";

export function summary(res: BulkStatusResult, to: Status): string {
  const parts = [`Moved ${res.updated.length} to ${statusLook(to).short}`];
  if (res.unchanged.length) parts.push(`${res.unchanged.length} already there`);
  if (res.kept_locked.length) {
    const kinds = [...new Set(res.kept_locked.map((k) => statusLook(k.status).short))].join(", ");
    parts.push(`${res.kept_locked.length} kept locked (${kinds})`);
  }
  if (res.missing.length) parts.push(`${res.missing.length} no longer in the database`);
  return parts.join(" · ");
}

export function useDecisions() {
  const bulk = useBulkStatus();
  const mutate = bulk.mutateAsync;
  const stackRef = useRef<UndoEntry[]>([]);
  const [depth, setDepth] = useState(0);
  const setStack = useCallback((next: UndoEntry[]) => {
    stackRef.current = next;
    setDepth(next.length);
  }, []);

  const chain = useRef<Promise<unknown>>(Promise.resolve());
  const [queued, setQueued] = useState(0);
  const enqueue = useCallback(<T,>(job: () => Promise<T>): Promise<T> => {
    setQueued((n) => n + 1);
    const run = chain.current.then(job).finally(() => setQueued((n) => n - 1));
    chain.current = run.catch(() => undefined);
    return run;
  }, []);

  const undo = useCallback(
    () =>
      enqueue(async () => {
        const entry = stackRef.current.at(-1);
        if (!entry) {
          notify({ tone: "info", text: "Nothing to undo." }, 3000);
          return;
        }
        setStack(stackRef.current.slice(0, -1));
        try {
          const results: BulkStatusResult[] = [];
          for (const b of undoBatches(entry)) results.push(await mutate(b));
          const notice = undoNotice(entry.label, results);
          addDecided(-results.reduce((n, r) => n + r.updated.length, 0));
          notify(notice, notice.tone === "info" ? 5000 : 12000);
        } catch (e) {
          setStack([...stackRef.current, entry]);
          notify({ tone: "error", text: `Undo failed: ${errorText(e)} Press U to try again.` });
        }
      }),
    [enqueue, mutate, setStack],
  );

  const decide = useCallback(
    (items: JobKey[], status: Status, unlock: Unlock): Promise<BulkStatusResult | null> => {
      if (!items.length) return Promise.resolve(null);
      return enqueue(async () => {
        try {
          const res = await mutate({ items, status, unlock });
          const label = `${items.length === 1 ? "1 row" : `${items.length} rows`} → ${statusLook(status).short}`;
          setStack(pushUndo(stackRef.current, { label, moved: res.updated }));
          addDecided(res.updated.length);
          const hint = lockedHint(res, unlock);
          notify({
            tone: res.kept_locked.length ? "warn" : "info",
            text: summary(res, status) + "." + hint,
            action: res.updated.length ? { label: "Undo", run: () => void undo() } : undefined,
          });
          return res;
        } catch (e) {
          notify({ tone: "error", text: `Status change failed: ${errorText(e)}` });
          return null;
        }
      });
    },
    [enqueue, mutate, undo, setStack],
  );

  return { decide, undo, canUndo: depth > 0, pending: queued > 0 };
}
