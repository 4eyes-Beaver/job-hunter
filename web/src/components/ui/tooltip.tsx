import { Tooltip as T } from "radix-ui";
import type { ReactNode } from "react";

export const TooltipProvider = T.Provider;

export function Tip({ text, children }: { text: string; children: ReactNode }) {
  return (
    <T.Root delayDuration={250}>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content
          sideOffset={6}
          className="z-50 max-w-xs rounded-md border border-line bg-card-2 px-2 py-1.5 text-xs text-ink shadow-(--shadow)"
        >
          {text}
        </T.Content>
      </T.Portal>
    </T.Root>
  );
}
