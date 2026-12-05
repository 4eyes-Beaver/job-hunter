import { useState } from "react";
import { apiBase, ApiError, errorText } from "@/api/client";
import { client, unwrap } from "@/api/client";
import { useScoring } from "@/api/queries";
import type { ImportResult, ScoresImportResult } from "@/api/types";
import { ErrorState, Loading } from "@/components/ErrorState";
import { PageHeader } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { useQueryClient } from "@tanstack/react-query";

const pctOr = (v: number | null) => (v === null ? "–" : `${(v * 100).toFixed(1)}%`);
const numOr = (v: number | null, d = 2) => (v === null ? "–" : v.toFixed(d));

async function postFitCsv(files: File[], unlockLive: boolean, dryRun: boolean): Promise<ImportResult> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  form.append("unlock_live", String(unlockLive));
  form.append("dry_run", String(dryRun));
  let res: Response;
  try {
    res = await fetch(`${apiBase()}/api/import/fit-csv`, { method: "POST", body: form });
  } catch {
    throw new ApiError(0, "The API did not answer");
  }
  const body: unknown = await res.json().catch(() => null);
  if (!res.ok || !isImportResult(body)) throw new ApiError(res.status, `Import failed (${res.status})`);
  return body;
}

function isImportResult(v: unknown): v is ImportResult {
  return typeof v === "object" && v !== null && "counts" in v && "log" in v && "dry_run" in v;
}

function FitCsvImport() {
  const qc = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [unlockLive, setUnlockLive] = useState(false);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const run = async (dry: boolean) => {
    setBusy(true);
    setErr(null);
    try {
      setResult(await postFitCsv(files, unlockLive, dry));
      if (!dry) void qc.invalidateQueries();
    } catch (e) {
      setErr(e);
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="pos-panel p-4" aria-label="Fit CSV import">
      <h2 className="panel-title">Import fit CSV</h2>
      <p className="mt-1 text-sm text-dim">Preview first. The preview runs on a copy of the database and writes nothing.</p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <input type="file" accept=".csv" multiple aria-label="Fit CSV files" data-testid="fit-csv-files"
          onChange={(e) => { setFiles([...(e.target.files ?? [])]); setResult(null); }}
          className="text-sm text-dim file:mr-2 file:rounded-md file:border file:border-line-strong file:bg-card-2 file:px-2 file:py-1 file:text-ink" />
        <label className="inline-flex items-center gap-1.5 text-sm text-ink">
          <input type="checkbox" className="size-4 accent-(--action)" checked={unlockLive} onChange={(e) => setUnlockLive(e.target.checked)} />
          Also update rows you already decided (locked, live or Skip)
        </label>
        <Button disabled={!files.length || busy} onClick={() => void run(true)} data-testid="fit-csv-preview">Preview</Button>
        <Button variant="primary" disabled={!result?.dry_run || busy} onClick={() => void run(false)} data-testid="fit-csv-apply">Apply import</Button>
      </div>
      {err !== null && <div className="mt-3"><ErrorState error={err} title="Import failed" /></div>}
      {result && (
        <div className="mt-3 text-sm" data-testid="fit-csv-result">
          <p className="text-ink">{result.dry_run ? "Preview" : "Imported"}: {Object.entries(result.counts).map(([k, v]) => `${v} ${k.replaceAll("_", " ")}`).join(" · ")}</p>
          <pre className="num mt-2 max-h-40 overflow-auto rounded-md bg-bg p-2 text-xs text-ink">{result.log.join("\n")}</pre>
        </div>
      )}
    </section>
  );
}

function ScoresJsonImport() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<ScoresImportResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = async (dry: boolean) => {
    setErr(null);
    let items: unknown;
    try {
      items = JSON.parse(text);
    } catch {
      setErr("That is not valid JSON.");
      return;
    }
    const list = Array.isArray(items) ? items : [items];
    const objs = list.filter((x): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x));
    if (objs.length !== list.length) return setErr("Each item must be a JSON object.");
    try {
      setResult(unwrap(await client.POST("/api/import/scores-json", { body: { items: objs, apply_status: true, dry_run: dry } })));
    } catch (e) {
      setErr(errorText(e));
    }
  };
  return (
    <section className="pos-panel p-4" aria-label="Chat JSON import">
      <h2 className="panel-title">Import scores JSON</h2>
      <p className="mt-1 text-sm text-dim">Paste the JSON from a chat scoring session. Preview runs on a copy of the database.</p>
      <textarea aria-label="Scores JSON" value={text} onChange={(e) => setText(e.target.value)} rows={4}
        className="num mt-3 w-full rounded-md border border-line-strong bg-bg p-2 text-xs text-ink" placeholder='[{"base_url": "...", "ref_id": "...", "anzsco_224712_score": 72}]' />
      <div className="mt-2 flex gap-2">
        <Button disabled={!text.trim()} onClick={() => void run(true)} data-testid="scores-json-preview">Preview</Button>
        <Button variant="primary" disabled={!result?.dry_run} onClick={() => void run(false)} data-testid="scores-json-apply">Apply import</Button>
      </div>
      {err && <p role="alert" className="mt-2 text-sm text-fail">{err}</p>}
      {result && <pre className="num mt-2 max-h-40 overflow-auto rounded-md bg-bg p-2 text-xs text-ink">{result.dry_run ? "Preview" : "Imported"} (exit {result.code})\n{result.log}</pre>}
    </section>
  );
}

export function ScoringPage() {
  const q = useScoring();
  const d = q.data;
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Scoring & eval" sub="JEV scorer readiness, evaluation runs and imports." />
      <div className="min-h-0 flex-1 space-y-4 overflow-auto p-6">
        {q.isError && <ErrorState error={q.error} retry={() => void q.refetch()} />}
        {q.isPending && <Loading what="scorer status" />}
        {d && (
          <>
            <section className="pos-panel p-4" aria-label="Scorer preflight" data-testid="preflight">
              <h2 className="panel-title" style={{ "--tone": d.preflight.ok ? "var(--ok)" : "var(--fail)" }}>Preflight</h2>
              <p className={d.preflight.ok ? "mt-2 text-sm text-ok" : "mt-2 text-sm text-fail"}>
                <span aria-hidden>{d.preflight.ok ? "✓ " : "✕ "}</span>{d.preflight.ok ? "The scorer can start." : "The scorer cannot start."}
              </p>
              <ul className="mt-1 list-disc pl-5 text-sm text-dim">{d.preflight.problems.map((p) => <li key={p}>{p}</li>)}</ul>
              <dl className="mt-3 grid grid-cols-4 gap-3 text-sm">
                <div><dt className="text-xs text-dim">Key loaded</dt><dd className="text-ink">{d.preflight.key_loaded ? "Yes" : "No"}</dd></div>
                <div><dt className="text-xs text-dim">Packs waiting</dt><dd className="num text-ink">{d.preflight.waiting_packs}</dd></div>
                <div><dt className="text-xs text-dim">Threshold</dt><dd className="num text-ink">{d.preflight.threshold.toFixed(2)}</dd></div>
                <div><dt className="text-xs text-dim">Core duties needed</dt><dd className="num text-ink">{d.preflight.min_core}</dd></div>
              </dl>
            </section>
            <section className="pos-panel" aria-label="Evaluation runs">
              <h2 className="panel-title flex! border-b border-line px-4 py-2.5">Evaluation runs <span className="font-normal tracking-normal text-dim normal-case">(read-only, from eval/jev/runs)</span></h2>
              <table className="w-full text-sm" data-testid="eval-table">
                <thead>
                  <tr className="text-right text-xs text-dim">
                    <th className="px-4 py-1.5 text-left font-medium">Run</th><th className="text-left font-medium">Split</th><th className="font-medium">Jobs</th>
                    <th className="font-medium">Precision</th><th className="font-medium">Recall</th><th className="font-medium">Flip rate</th>
                    <th className="font-medium">Fit Spearman</th><th className="px-4 font-medium">Median latency</th>
                  </tr>
                </thead>
                <tbody>
                  {d.eval_runs.flatMap((r) =>
                    Object.entries(r.splits).map(([split, m]) => (
                      <tr key={r.name + split} className="num border-t border-line text-right text-ink">
                        <td className="px-4 py-1.5 text-left font-sans">{r.name}</td><td className="text-left font-sans text-dim">{split}</td>
                        <td>{m.jobs ?? "–"}</td><td>{pctOr(m.precision)}</td><td>{pctOr(m.recall)}</td><td>{pctOr(m.flip_rate)}</td>
                        <td>{numOr(m.fit_spearman)}</td><td className="px-4">{m.latency_median_s === null ? "–" : `${m.latency_median_s.toFixed(2)} s`}</td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
              {d.reports.length > 0 && <p className="border-t border-line px-4 py-2 text-xs text-dim">Reports: {d.reports.join(", ")}</p>}
            </section>
          </>
        )}
        <div className="grid grid-cols-2 gap-4">
          <FitCsvImport />
          <ScoresJsonImport />
        </div>
      </div>
    </div>
  );
}
