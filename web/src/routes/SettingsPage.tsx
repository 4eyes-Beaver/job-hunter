import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useHealth, useMeta } from "@/api/queries";
import { PageHeader } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { HOTKEYS } from "@/domain/triage";
import { STATUS_MEANING, STATUSES, statusLook } from "@/domain/status";
import { updateSettings, useSettings, type Density, type Theme } from "@/lib/settings";
import { cn } from "@/lib/cn";

function Choice<T extends string>({ label, value, options, onChange, testId }: {
  label: string; value: T; options: ReadonlyArray<{ value: T; label: string }>; onChange: (v: T) => void; testId: string;
}) {
  return (
    <fieldset>
      <legend className="mb-1 text-sm text-ink">{label}</legend>
      <div className="inline-flex rounded-md border border-line-strong p-0.5" role="radiogroup" aria-label={label}>
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={value === o.value}
            data-testid={`${testId}-${o.value}`}
            onClick={() => onChange(o.value)}
            className={cn("rounded px-3 py-1 text-sm", value === o.value ? "bg-selected text-selected-ink" : "text-dim hover:text-ink")}
          >
            {o.label}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export function SettingsPage() {
  const s = useSettings();
  const meta = useMeta();
  const health = useHealth();
  const qc = useQueryClient();
  const [base, setBase] = useState(s.apiBase);
  const m = meta.data;
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Settings" />
      <div className="min-h-0 flex-1 space-y-6 overflow-auto p-6">
        <section className="max-w-2xl space-y-3 pos-panel p-4" aria-label="Connection">
          <h2 className="panel-title">Connection</h2>
          <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); updateSettings({ apiBase: base.trim() }); void qc.invalidateQueries(); }}>
            <label className="flex flex-1 flex-col gap-1 text-xs text-dim">
              API base URL (empty = same origin, through the dev proxy)
              <input data-testid="api-base" value={base} onChange={(e) => setBase(e.target.value)} placeholder="http://127.0.0.1:8000" className="h-8 rounded-md border border-line-strong bg-bg px-2 text-sm text-ink" />
            </label>
            <Button type="submit" data-testid="api-base-save">Save and reconnect</Button>
          </form>
          <dl className="grid grid-cols-[10rem_1fr] gap-y-1 text-sm">
            <dt className="text-dim">Health</dt>
            <dd data-testid="settings-health" className={health.isSuccess ? "text-ok" : health.isPending ? "text-dim" : "text-fail"}>{health.isSuccess ? "✓ Connected" : health.isPending ? "○ Checking…" : "✕ Not reachable"}</dd>
            <dt className="text-dim">API version</dt><dd className="num text-ink">{m?.api_version ?? "–"}</dd>
            <dt className="text-dim">Database</dt><dd className="num break-all text-ink">{m?.db_path ?? "–"}</dd>
            <dt className="text-dim">JEV model</dt><dd className="num text-ink">{m?.jev.model ?? "–"} · threshold {m?.jev.threshold.toFixed(2) ?? "–"}</dd>
          </dl>
        </section>
        <section className="max-w-2xl space-y-4 pos-panel p-4" aria-label="Display">
          <h2 className="panel-title">Display</h2>
          <Choice<Theme> label="Theme" testId="theme" value={s.theme} onChange={(theme) => updateSettings({ theme })}
            options={[{ value: "dark", label: "Dark" }, { value: "light", label: "Light" }]} />
          <Choice<Density> label="Row height" testId="density" value={s.density} onChange={(density) => updateSettings({ density })}
            options={[{ value: "compact", label: "Compact (32 px)" }, { value: "comfortable", label: "Comfortable (40 px)" }]} />
        </section>
        <section className="max-w-2xl space-y-3 pos-panel p-4" aria-label="Status meanings" data-testid="status-meanings">
          <h2 className="panel-title">Status meanings</h2>
          <p className="max-w-[68ch] text-sm text-dim">Each status has one meaning. JEV sets only Skip and Pending review. Passed and Rejected come only from you.</p>
          <dl className="grid grid-cols-[10rem_1fr] gap-x-3 gap-y-1 text-sm">
            {STATUSES.map((st) => (
              <div key={st} className="contents" data-testid={`status-meaning-${st.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`}>
                <dt className="text-ink">{statusLook(st).glyph} {statusLook(st).short}</dt>
                <dd className="text-dim">{STATUS_MEANING[st]}</dd>
              </div>
            ))}
          </dl>
        </section>
        <section className="max-w-2xl space-y-3 pos-panel p-4" aria-label="Locks">
          <h2 className="panel-title">Locks</h2>
          <div className="max-w-[68ch] text-sm text-dim">
            <p><span className="text-ink">Protected:</span> {m?.protected.map((x) => statusLook(x).short).join(", ") ?? "–"}. Imports and runs never change these. You change them only with Unlock on, except the forward moves below.</p>
            <p className="mt-1" data-testid="review-lock-rule"><span className="text-ink">Pending review:</span> runs and imports may write scores, but they never change the status. Your triage moves it in one step: {m ? (m.user_forward["Pending Review"] ?? []).map((x) => statusLook(x).short).join(", ") : "–"}. Undo puts it back. Other moves need Unlock.</p>
            <p className="mt-1" data-testid="unlock-rule"><span className="text-ink">Unlock</span> applies to one change (one row, or one bulk move), then the locks are on again.</p>
            <p className="mt-1"><span className="text-ink">Forward moves without Unlock:</span> {m ? Object.entries(m.allowed_forward).map(([f, t]) => `${f} → ${t.join(" or ")}`).join("; ") : "–"}.</p>
            <p className="mt-1" data-testid="application-rule"><span className="text-ink">Application:</span> Apply, Watch, Passed, New and Skip move to Applied (Shift+A) without Unlock, and the move stamps the applied date. Pending review moves to Applied without Unlock too.</p>
            <p className="mt-1"><span className="text-ink">Bulk changes</span> keep locked rows and tell you how many. Undo restores only the rows that moved; Undo out of Applied clears the applied date.</p>
            <p className="mt-1"><span className="text-ink">No reply:</span> Applied rows open {m?.no_reply_after_days ?? 14}+ days move to No reply after applied at the start of each run, or when you press the button on Analytics.</p>
          </div>
        </section>
        <section className="max-w-2xl pos-panel p-4" aria-label="Hotkeys">
          <h2 className="panel-title mb-3">Hotkeys (register)</h2>
          <dl className="grid grid-cols-[9.5rem_1fr] gap-y-1 text-sm">
            {HOTKEYS.map((h) => <div key={h.keys} className="contents"><dt className="num text-ink">{h.keys}</dt><dd className="text-dim">{h.does}</dd></div>)}
          </dl>
        </section>
      </div>
    </div>
  );
}
