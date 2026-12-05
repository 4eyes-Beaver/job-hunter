import { useNavigate } from "@tanstack/react-router";
import { Dialog as D } from "radix-ui";
import { useEffect, useId, useMemo, useState, type KeyboardEvent, type ReactNode } from "react";
import { jobId } from "@/api/keys";
import { useJobSearch } from "@/api/queries";
import { COMMANDS, filterCommands, isPaletteKey, jobCommand, moveCursor, type Command, type PaletteTarget } from "@/domain/palette";
import { statusLook } from "@/domain/status";
import { cn } from "@/lib/cn";
import { ArrowRight, FileText, Search, Zap } from "lucide-react";

type ViewProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  query: string;
  onQuery: (q: string) => void;
  commands: readonly Command[];
  jobsLoading?: boolean;
  onRun: (target: PaletteTarget) => void;
};

const GROUP_ICON = { "Go to": ArrowRight, Actions: Zap, Jobs: FileText } as const;

export function CommandPaletteView({ open, onOpenChange, query, onQuery, commands, jobsLoading, onRun }: ViewProps) {
  const [cursor, setCursor] = useState(0);
  const listId = useId();
  const safe = Math.min(cursor, Math.max(0, commands.length - 1));
  const run = (c: Command | undefined) => {
    if (!c) return;
    onOpenChange(false);
    onRun(c.target);
  };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setCursor(moveCursor(safe, e.key === "ArrowDown" ? 1 : -1, commands.length));
    } else if (e.key === "Enter") {
      e.preventDefault();
      run(commands[safe]);
    }
  };
  return (
    <D.Root open={open} onOpenChange={(o) => { onOpenChange(o); if (!o) setCursor(0); }}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-bg/70 backdrop-blur-[2px]" />
        <D.Content
          data-testid="palette"
          aria-describedby={undefined}
          className="fixed top-[14vh] left-1/2 z-50 w-[min(640px,calc(100vw-32px))] -translate-x-1/2 overflow-hidden rounded-xl border border-line-strong bg-panel shadow-(--shadow)"
        >
          <D.Title className="sr-only">Command palette</D.Title>
          <div className="flex items-center gap-3 border-b border-line px-4 focus-within:border-selected">
            <Search className="size-4 text-dim" aria-hidden />
            <input
              autoFocus
              data-testid="palette-input"
              aria-label="Search pages, actions and jobs"
              role="combobox"
              aria-expanded
              aria-controls={listId}
              aria-activedescendant={commands[safe] ? `${listId}-${commands[safe].id}` : undefined}
              value={query}
              onChange={(e) => { onQuery(e.target.value); setCursor(0); }}
              onKeyDown={onKey}
              placeholder="Search pages, actions and jobs…"
              className="palette-input h-13 flex-1 bg-transparent text-base text-ink placeholder:text-dim"
            />
            <kbd className="rounded border border-line-strong px-1.5 font-mono text-xs text-dim">Esc</kbd>
          </div>
          <ul id={listId} role="listbox" aria-label="Commands" className="max-h-[52vh] overflow-auto p-2" data-testid="palette-list">
            {commands.length === 0 && (
              <li className="px-3 py-6 text-center text-sm text-dim" data-testid="palette-empty">
                {jobsLoading ? "Searching jobs…" : `Nothing matches “${query}”.`}
              </li>
            )}
            {commands.map((c, i) => {
              const head: ReactNode = c.group !== commands[i - 1]?.group ? (
                <li key={`group-${c.group}`} role="presentation" className="label-wide px-3 pt-3 pb-1 text-[11px] text-dim">{c.group}</li>
              ) : null;
              const on = i === safe;
              const Icon = GROUP_ICON[c.group];
              return [
                head,
                <li
                  key={c.id}
                  id={`${listId}-${c.id}`}
                  role="option"
                  aria-selected={on}
                  data-testid="palette-item"
                  data-id={c.id}
                  onMouseMove={() => setCursor(i)}
                  onClick={() => run(c)}
                  className={cn(
                    "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm",
                    on ? "bg-card-2 text-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--selected)_45%,var(--line))]" : "text-ink",
                  )}
                >
                  <Icon aria-hidden className={cn("size-4", on ? "text-selected" : "text-dim")} />
                  <span className="min-w-0 flex-1 truncate font-medium">{c.label}</span>
                  <span className="truncate text-xs text-dim">{c.hint}</span>
                  {on && <kbd className="rounded border border-line-strong px-1 font-mono text-[11px] text-dim" aria-hidden>↵</kbd>}
                </li>,
              ];
            })}
          </ul>
          <div className="flex items-center gap-4 border-t border-line px-4 py-2 text-xs text-dim">
            <span><kbd className="font-mono">↑</kbd> <kbd className="font-mono">↓</kbd> move</span>
            <span><kbd className="font-mono">↵</kbd> open</span>
            <span><kbd className="font-mono">Esc</kbd> close</span>
            <span className="ml-auto">Type 2 letters to search jobs</span>
          </div>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

let setOpenGlobal: ((o: boolean) => void) | null = null;
export const openPalette = (): void => setOpenGlobal?.(true);

export function usePaletteHotkey(setOpen: (f: (o: boolean) => boolean) => void): void {
  useEffect(() => {
    setOpenGlobal = (o) => setOpen(() => o);
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (isPaletteKey(e)) {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      setOpenGlobal = null;
    };
  }, [setOpen]);
}

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const navigate = useNavigate();
  const jobs = useJobSearch(open ? query : "");
  usePaletteHotkey(setOpen);
  const commands = useMemo(() => {
    const found = filterCommands(COMMANDS, query);
    const rows = query.trim().length >= 2 ? jobs.data?.rows ?? [] : [];
    return [...found, ...rows.map((r) => jobCommand({ id: jobId(r), title: r.title, company: r.company, status: statusLook(r.status).short, query: query.trim() }))];
  }, [query, jobs.data]);
  return (
    <CommandPaletteView
      open={open}
      onOpenChange={(o) => { setOpen(o); if (!o) setQuery(""); }}
      query={query}
      onQuery={setQuery}
      commands={commands}
      jobsLoading={jobs.isFetching}
      onRun={(t) => void navigate({ to: t.to, search: t.search ?? {} })}
    />
  );
}

export function PaletteTrigger() {
  const mac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
  return (
    <button type="button" onClick={openPalette} data-testid="palette-open" aria-label="Open the command palette"
      aria-keyshortcuts={mac ? "Meta+K" : "Control+K"}
      className="flex h-9 w-64 shrink-0 items-center gap-2.5 whitespace-nowrap rounded-lg border border-line-strong bg-panel px-3 text-sm text-dim hover:border-dim hover:text-ink">
      <Search className="size-4" aria-hidden />
      <span className="flex-1 text-left">Search or run a command</span>
      <kbd className="rounded border border-line-strong px-1 font-mono text-[11px]">{mac ? "⌘" : "Ctrl"}</kbd>
      <kbd className="rounded border border-line-strong px-1 font-mono text-[11px]">K</kbd>
    </button>
  );
}
