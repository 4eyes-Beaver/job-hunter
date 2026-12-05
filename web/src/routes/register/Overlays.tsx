import { useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { HOTKEYS } from "@/domain/triage";

export function HotkeyOverlay({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-bg/70" onClick={onClose}>
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label="Keyboard shortcuts"
        tabIndex={-1}
        data-testid="hotkey-overlay"
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => (e.key === "Escape" || e.key === "?") && onClose()}
        className="w-[28rem] pos-panel-2 p-5 shadow-(--shadow)"
      >
        <h2 className="mb-3 text-lg font-semibold text-ink">Keyboard shortcuts</h2>
        <dl className="grid grid-cols-[9.5rem_1fr] gap-y-2 text-sm">
          {HOTKEYS.map((h) => (
            <div key={h.keys} className="contents">
              <dt className="num text-ink">{h.keys}</dt>
              <dd className="text-dim">{h.does}</dd>
            </div>
          ))}
        </dl>
        <p className="mt-3 text-xs text-dim">Shortcuts do nothing while you type in a field.</p>
        <div className="mt-4 text-right"><Button data-testid="hotkey-overlay-close" onClick={onClose}>Close</Button></div>
      </div>
    </div>
  );
}
