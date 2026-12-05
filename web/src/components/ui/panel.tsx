import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

export type LampTone = "selected" | "ok" | "amber" | "fail" | "dim" | "gold";

export function LampPanel({ tone, title, titleId, state, big, foot, priority, live, className, testId, children }: {
  tone: LampTone; title: string; titleId: string; state?: ReactNode; big?: ReactNode; foot?: ReactNode;
  priority?: boolean; live?: boolean; className?: string; testId?: string; children: ReactNode;
}) {
  return (
    <article aria-labelledby={titleId} data-testid={testId} className={cn("pos-panel flex min-w-0 flex-col overflow-hidden", className)}
      style={{ "--tone": `var(--${tone})` }}>
      <header className={cn(priority ? "lamp-head" : "tone-head", "flex items-center gap-3 px-5 py-3.5")}>
        <span aria-hidden className={cn("lamp", live && "lamp-live")} />
        <h2 id={titleId} className="label-wide text-[13px] text-ink">{title}</h2>
        {state && <div className="min-w-0 text-[12.5px] text-dim">{state}</div>}
        {big !== undefined && <span className="display-num ml-auto text-3xl leading-8 font-semibold">{big}</span>}
      </header>
      <div className="min-h-0 flex-1">{children}</div>
      {foot && <footer className="flex items-center gap-4 border-t border-line px-5 py-3 text-[12.5px] text-dim">{foot}</footer>}
    </article>
  );
}
