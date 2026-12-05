import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { REPLAY_SPEEDS, speedLabel, type ReplaySpeed } from "@/domain/replay";
import { cn } from "@/lib/cn";

export function SpeedPicker({ id, speed, onSpeed }: { id: string; speed: ReplaySpeed; onSpeed: (s: ReplaySpeed) => void }) {
  const [open, setOpen] = useState(false);
  const options = `${id}-speed-options`;
  return (
    <span className="flex items-center gap-1" data-testid={`${id}-speed-picker`}>
      <Button size="sm" onClick={() => setOpen((o) => !o)} data-testid={`${id}-speed-toggle`} aria-expanded={open} aria-controls={options}
        aria-label={`Replay speed: ${speedLabel(speed)}. ${open ? "Close" : "Change"}`} title="Replay length from start to end">
        <span className="text-dim">Replay</span> <span className="num text-ink">{speedLabel(speed)}</span>
        <ChevronDown className={cn("size-3.5 transition-transform", open && "rotate-180")} aria-hidden />
      </Button>
      {open && (
        <span id={options} role="radiogroup" aria-label="Replay speed" className="flex items-center gap-1">
          {REPLAY_SPEEDS.map((s) => (
            <Button key={s} size="sm" role="radio" aria-checked={s === speed} data-testid={`${id}-speed-${s / 1000}s`}
              variant={s === speed ? "primary" : "default"} className="num min-w-10"
              onClick={() => { onSpeed(s); setOpen(false); }}>
              {speedLabel(s)}
            </Button>
          ))}
        </span>
      )}
    </span>
  );
}
