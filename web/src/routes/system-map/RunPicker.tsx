import { ChevronDown, Search } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from "react";
import type { Run } from "@/api/types";
import { moveCursor } from "@/domain/palette";
import { filterRuns, formatDuration, keyCount, mergeRuns, PICKER_RECENT, runSeconds, runType, sydneyLabel } from "@/domain/runPicker";
import { cn } from "@/lib/cn";

const SEARCH_DEBOUNCE_MS = 250;

type Props = {
  recent: readonly Run[];
  found: readonly Run[] | undefined;
  searching: boolean;
  onQuery: (q: string) => void;
  picked: Run | undefined;
  onPick: (run: Run) => void;
};

function RunRow({ run }: { run: Run }) {
  return (
    <>
      <span className="num w-[176px] shrink-0 whitespace-nowrap text-ink">{sydneyLabel(run.started_at)}</span>
      <span className="w-[104px] shrink-0 text-dim">{runType(run)}</span>
      <span className={cn("w-[52px] shrink-0", run.state === "failed" ? "text-fail" : run.state === "done" ? "text-ok" : "text-amber")}>{run.state}</span>
      <span className="num w-[72px] shrink-0 text-dim">{formatDuration(runSeconds(run))}</span>
      <span className="num min-w-0 flex-1 truncate text-right text-ink">{keyCount(run)}</span>
    </>
  );
}

export function RunPicker({ recent, found, searching, onQuery, picked, onPick }: Props) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [cursor, setCursor] = useState(0);
  const listId = useId();
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const query = text.trim();

  useEffect(() => {
    const t = window.setTimeout(() => onQuery(query), SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(t);
  }, [query, onQuery]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (box.current && e.target instanceof Node && !box.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const shown = useMemo(
    () => (query ? filterRuns(mergeRuns(found, recent), query).slice(0, 50) : recent.slice(0, PICKER_RECENT)),
    [query, found, recent],
  );
  const safe = Math.min(cursor, Math.max(0, shown.length - 1));
  const close = () => {
    setOpen(false);
    trigger.current?.focus();
  };
  const pick = (r: Run | undefined) => {
    if (!r) return;
    onPick(r);
    setText("");
    close();
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setCursor(moveCursor(safe, e.key === "ArrowDown" ? 1 : -1, shown.length));
    } else if (e.key === "Enter") {
      e.preventDefault();
      pick(shown[safe]);
    } else if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    }
  };

  return (
    <div ref={box} className="relative">
      <button ref={trigger} type="button" data-testid="run-picker" aria-label="Pick a run to replay" aria-haspopup="listbox" aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className={cn("flex h-8 items-center gap-2 rounded-md border bg-card-2 px-2.5 text-xs text-ink hover:border-selected",
          open ? "border-selected" : "border-line-strong")}>
        <span className="label-wide text-[10px] text-dim">Run</span>
        {picked ? <span className="num">{sydneyLabel(picked.started_at)} · {runType(picked)} · {picked.state}</span> : <span className="text-dim">No run yet</span>}
        <ChevronDown className="size-3.5 text-dim" aria-hidden />
      </button>
      {open && (
        <div data-testid="run-picker-panel" className="absolute top-9 right-0 z-30 w-[600px] overflow-hidden rounded-lg border border-line-strong bg-panel shadow-(--shadow)">
          <div className="flex items-center gap-2 border-b border-line px-3 focus-within:border-selected">
            <Search className="size-3.5 text-dim" aria-hidden />
            <input autoFocus data-testid="run-picker-input" aria-label="Search runs" role="combobox" aria-expanded aria-controls={listId}
              aria-autocomplete="list" aria-activedescendant={shown[safe] ? `${listId}-${shown[safe].run_id}` : undefined}
              value={text} onChange={(e) => { setText(e.target.value); setCursor(0); }} onKeyDown={onKey}
              placeholder="Search all runs: id, date (26/10, 26 Oct), type, status…"
              className="h-10 flex-1 bg-transparent text-sm text-ink placeholder:text-dim" />
            {searching && <span className="text-[11px] text-dim">searching…</span>}
          </div>
          <p className="label-wide px-3 pt-2 pb-1 text-[10px] text-dim">
            {query ? `${shown.length} run${shown.length === 1 ? "" : "s"} match` : `${Math.min(PICKER_RECENT, recent.length)} newest runs · type to search all`}
          </p>
          <ul id={listId} role="listbox" aria-label="Runs" data-testid="run-picker-list" className="max-h-80 overflow-auto px-1.5 pb-1.5">
            {shown.length === 0 && (
              <li className="px-3 py-5 text-center text-sm text-dim" data-testid="run-picker-empty">{searching ? "Searching runs…" : `No run matches “${query}”.`}</li>
            )}
            {shown.map((r, i) => {
              const on = i === safe;
              return (
                <li key={r.run_id} id={`${listId}-${r.run_id}`} role="option" aria-selected={on} data-testid="run-picker-option" data-run={r.run_id}
                  title={r.run_id} onMouseMove={() => setCursor(i)} onClick={() => pick(r)}
                  className={cn("flex cursor-pointer items-center gap-3 rounded-md px-2.5 py-1.5 text-xs",
                    on && "bg-card-2 shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--selected)_45%,var(--line))]",
                    picked?.run_id === r.run_id && "border-l-2 border-selected")}>
                  <RunRow run={r} />
                </li>
              );
            })}
          </ul>
          <div className="flex items-center gap-4 border-t border-line px-3 py-1.5 text-[11px] text-dim">
            <span><kbd className="font-mono">↑</kbd> <kbd className="font-mono">↓</kbd> move</span>
            <span><kbd className="font-mono">↵</kbd> replay</span>
            <span><kbd className="font-mono">Esc</kbd> close</span>
            <span className="ml-auto">Times in Sydney</span>
          </div>
        </div>
      )}
    </div>
  );
}
