import { DropdownMenu as M } from "radix-ui";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/cn";

export type Option = { value: string; label: string; count?: number };

export function MultiMenu(props: {
  label: string;
  testId: string;
  options: Option[];
  selected: string[];
  onChange: (next: string[]) => void;
  isFilter?: boolean;
}) {
  const { label, options, selected, onChange, testId, isFilter = true } = props;
  const toggle = (v: string) =>
    onChange(selected.includes(v) ? selected.filter((x) => x !== v) : [...selected, v]);
  return (
    <M.Root>
      <M.Trigger
        data-testid={testId}
        className={cn(
          "inline-flex h-8 items-center gap-1 rounded-md border border-line-strong bg-card px-2.5 text-sm text-ink hover:bg-card-2",
          isFilter && selected.length > 0 && "border-selected",
        )}
      >
        {label}
        {!isFilter ? (
          <span className="num text-xs text-dim">({selected.length} of {options.length})</span>
        ) : selected.length > 0 ? (
          <span className="num text-xs text-dim">({selected.length})</span>
        ) : (
          <span className="text-dim">: all</span>
        )}
        <ChevronDown className="size-3.5 text-dim" aria-hidden />
      </M.Trigger>
      <M.Portal>
        <M.Content
          align="start"
          sideOffset={4}
          className="z-50 max-h-80 min-w-48 overflow-auto rounded-md border border-line bg-card-2 p-1 text-sm shadow-(--shadow)"
        >
          {options.map((o) => (
            <M.CheckboxItem
              key={o.value}
              checked={selected.includes(o.value)}
              onSelect={(e) => {
                e.preventDefault();
                toggle(o.value);
              }}
              className="flex cursor-default items-center gap-2 rounded px-2 py-1.5 text-ink outline-none data-[highlighted]:bg-card"
            >
              <span className="w-3 text-selected" aria-hidden>
                <M.ItemIndicator>✓</M.ItemIndicator>
              </span>
              <span className="flex-1">{o.label}</span>
              {o.count !== undefined && <span className="num text-xs text-dim">{o.count}</span>}
            </M.CheckboxItem>
          ))}
        </M.Content>
      </M.Portal>
    </M.Root>
  );
}
