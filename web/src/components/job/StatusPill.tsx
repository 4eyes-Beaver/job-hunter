import { Lock as LockIcon } from "lucide-react";
import type { Lock, Status } from "@/api/types";
import { lockText, statusLook } from "@/domain/status";
import { TONE_BORDER, TONE_TEXT } from "@/domain/tone";
import { matchTier, TIER_LOOK } from "@/domain/tier";
import { cn } from "@/lib/cn";
import { Tip } from "@/components/ui/tooltip";

export function StatusPill({ status }: { status: Status }) {
  const look = statusLook(status);
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs whitespace-nowrap",
        TONE_BORDER[look.tone],
      )}
    >
      <span className={TONE_TEXT[look.tone]} aria-hidden>
        {look.glyph}
      </span>
      <span className="text-ink">{look.short}</span>
    </span>
  );
}

export function LockBadge({ lock }: { lock: Lock }) {
  const text = lockText(lock);
  return (
    <Tip text={text}>
      <span
        role="img"
        tabIndex={0}
        aria-label={lock === "protected" ? "Locked: protected status" : "Locked: pending review"}
        className="inline-flex text-dim"
      >
        <LockIcon className="size-3.5" aria-hidden />
      </span>
    </Tip>
  );
}

export function TierChip({ anzsco, fit }: { anzsco: number | null; fit: number | null }) {
  const tier = matchTier(anzsco, fit);
  const look = TIER_LOOK[tier];
  return (
    <span
      data-testid="tier-chip"
      data-tier={tier}
      title={look.rule}
      className={cn(
        "inline-flex items-center rounded-full border px-2 py-0.5 text-xs whitespace-nowrap",
        TONE_BORDER[look.tone],
        TONE_TEXT[look.tone],
      )}
    >
      {look.label}
    </span>
  );
}
