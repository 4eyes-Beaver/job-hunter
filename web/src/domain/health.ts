import type { JobFlag, RunCheck, Severity } from "@/api/types";
import type { Tone as AnyTone } from "./tone";

export const CHECKS = [
  "run_outcome", "pack_scope",
  "input_boards", "input_descriptions", "input_truncated",
  "trace_scored", "trace_archive", "trace_imported", "jev_errors",
  "drift_accept_rate", "drift_unknown", "drift_fit",
  "review_near_threshold", "review_fs_disagree", "review_contradiction",
  "canary", "jev_model", "latency_p95", "tokens_per_job", "health_error",
  "one_database", "scores_in_register", "stray_database", "run_history_missing",
] as const;
export type CheckName = (typeof CHECKS)[number];

const isCheck = (s: string): s is CheckName => CHECKS.some((c) => c === s);

export const CHECK_TEXT: Record<CheckName, { title: string; todo: string }> = {
  input_boards: { title: "Every board gave cards", todo: "Open the card log. A 0-card board or a 403 means the board blocked the scraper or changed its page." },
  input_descriptions: { title: "Descriptions are complete", todo: "Short or empty descriptions give weak scores. Check the scraper for that board." },
  input_truncated: { title: "Descriptions are not cut off", todo: "Many ads at one length means a cap. Find it in the scraper or the board. Ads an old pack cut to 1800 characters are flagged and named here; run pipeline.py flag-cut-descriptions, then the next scrape stores their full text." },
  trace_scored: { title: "Every packed job was scored", todo: "Resume the run. If it fails again, read the scoring log for the JEV error." },
  trace_archive: { title: "Only fully scored packs are archived", todo: "Move the pack back from OLD and resume the run so the missing jobs are scored." },
  trace_imported: { title: "Every scored job reached the register", todo: "Run import_scores.py for the pack and read its output." },
  jev_errors: { title: "JEV answered without errors", todo: "Auth: replace the key. Rate limit or timeout: resume later. Schema: JEV changed its answer shape." },
  drift_accept_rate: { title: "Accept rate is near the baseline", todo: "Open the accepted jobs and check them by hand. A jump often means JEV or the inputs changed." },
  drift_unknown: { title: "Few jobs without a decision", todo: "Jobs without a decision are not triaged. Resume the run or score them again." },
  drift_fit: { title: "Fit scores match recent runs", todo: "Compare a few jobs with an earlier run. Shifted fit scores change the order of the register." },
  review_near_threshold: { title: "Jobs near the 0.55 line", todo: "Filter the register by the review badge and decide these jobs yourself." },
  review_fs_disagree: { title: "Financial services sources agree", todo: "Check the employer. The roster and JEV disagree." },
  review_contradiction: { title: "Decisions match the rules", todo: "JEV gave a decision its own answers do not support. Review these jobs by hand." },
  canary: { title: "Golden jobs score the same", todo: "JEV behaviour changed. Do not trust this run's decisions until you check the golden jobs." },
  jev_model: { title: "JEV model did not change", todo: "A new model can shift scores. Watch the canary and drift checks for the next runs." },
  latency_p95: { title: "JEV latency is normal", todo: "Display only. Slow answers make runs longer but do not change scores." },
  tokens_per_job: { title: "Tokens per job are normal", todo: "Display only. Long descriptions or a new prompt cost more." },
  run_outcome: { title: "The run finished", todo: "Read the error and the failed step above. Fix the cause, then Resume the run. The other checks only cover the steps before the failure. \"interrupted: the API or process stopped\" means nothing failed in the run itself: Resume it." },
  pack_scope: { title: "What the run packed", todo: "Display only. The statuses the run packed, how many, and the max jobs cap." },
  health_error: { title: "The health checks finished", todo: "Read the run log. The checks raised an error, so this run has no health result." },
  one_database: { title: "Scrape and import used one database", todo: "A card or an import wrote to another jobs.sqlite, so those jobs were not packed or shown. Move them with recover-scores --from-db, then remove the other file." },
  scores_in_register: { title: "Every JEV score is in the register", todo: "Scores were made and not written to jobs. Run python pipeline.py recover-scores --run <run id> (a dry run), then again with --apply. JEV is not called again." },
  stray_database: { title: "Only one jobs database", todo: "Another jobs.sqlite sits in the job_hunter folder. After recovery, move it out of the folder so nothing writes to it." },
  run_history_missing: { title: "Every scored run is in this database", todo: "The database was replaced after these runs. Run recover-scores --run <run id> --from-db <the old jobs.sqlite>." },
};

export function checkText(name: string): { title: string; todo: string } {
  return isCheck(name) ? CHECK_TEXT[name] : { title: name.replaceAll("_", " "), todo: "" };
}

export type Tone = Extract<AnyTone, "ok" | "warn" | "fail" | "quiet">;

export function healthLook(s: Severity | null | undefined): { text: string; glyph: string; tone: Tone } {
  switch (s) {
    case "ok": return { text: "Checks passed", glyph: "●", tone: "ok" };
    case "warn": return { text: "Warnings", glyph: "▲", tone: "warn" };
    case "fail": return { text: "Checks failed", glyph: "✕", tone: "fail" };
    case null:
    case undefined: return { text: "Not checked", glyph: "○", tone: "quiet" };
  }
}

type Look = { text: string; glyph: string; tone: Tone };

export function runHealthLook(run: { state?: string | null; health: Severity | null | undefined; checks?: readonly RunCheck[] }): Look {
  const failed = run.state === "failed" || run.checks?.some((c) => c.check === "run_outcome" && c.severity === "fail");
  if (failed) return { text: "Run failed", glyph: "✕", tone: "fail" };
  if (run.checks && run.checks.length === 0) return healthLook(null);
  return healthLook(run.health);
}

export function healthSummary(checks: readonly RunCheck[]): string {
  const fail = checks.filter((c) => c.severity === "fail").length;
  const warn = checks.filter((c) => c.severity === "warn").length;
  if (!checks.length) return "No checks for this run.";
  if (!fail && !warn) return `All ${checks.length} checks passed.`;
  return [fail && `${fail} failed`, warn && `${warn} ${warn === 1 ? "warning" : "warnings"}`].filter(Boolean).join(", ") + ".";
}

export function runHealthSummary(state: string | null | undefined, checks: readonly RunCheck[]): string {
  if (state !== "failed" || checks.some((c) => c.check === "run_outcome")) return healthSummary(checks);
  return checks.length ? `The run failed. Its ${checks.length} stored checks only cover the steps before the failure.` : "The run failed before any check ran.";
}

export const needsAttention = (checks: readonly RunCheck[]): RunCheck[] => checks.filter((c) => c.severity !== "ok");

export function flagLabel(f: JobFlag["flag"]): string {
  switch (f) {
    case "near_threshold": return "Near threshold, review";
    case "fs_disagree": return "FS sources disagree";
    case "contradiction": return "Decision contradicts rules";
  }
}
