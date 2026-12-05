import type { JevCall } from "@/api/types";

export function jevCall(over: Partial<JevCall> = {}): JevCall {
  return {
    id: 1, run_id: "20261025_005048_667b", base_url: "https://x", ref_id: "1", call_kind: "ad", question_set: "ad",
    attempt: 1, model: "jev-1.14.0", request_hash: "abc", answers: {}, choice_probs: {}, title: "Process analyst",
    company: "Bank", source: "seek", category: "banks", desc_chars: 1800, desc_truncated: false, fs_roster: true,
    decision: "accept", reason: null, anzsco_score: 70, fit_level: 2.6, fit_score: 65, tier: "top", deciding_p: 0.9,
    deciding_question: "anzsco_t5", latency_ms: 150, tokens: 2500, error_category: "", origin: "scorer",
    created_at: "2026-10-25T00:50:48.100+00:00", flags: [], ...over,
  };
}

export function mixedBatch(): JevCall[] {
  const t = (s: number) => `2026-10-25T00:50:${String(10 + s).padStart(2, "0")}.000+00:00`;
  const rows: JevCall[] = [];
  let id = 1;
  const add = (over: Partial<JevCall>) => rows.push(jevCall({ id, ref_id: String(id), created_at: t(id), ...over })) && id++;
  for (let i = 0; i < 3; i++) add({ source: "seek", decision: "accept", deciding_p: 0.9, fit_score: 70 + i });
  for (let i = 0; i < 2; i++) add({ source: "linkedin", decision: "accept", deciding_p: 0.6, fit_score: 50 });
  for (let i = 0; i < 4; i++) add({ source: "indeed", decision: "reject", deciding_p: 0.95, deciding_question: "ex_ict", fit_score: 12 + i });
  add({ source: "indeed", decision: null, error_category: "timeout", fit_score: null, anzsco_score: null });
  add({ question_set: "fit", decision: "accept" });
  add({ call_kind: "canary", decision: "reject", deciding_question: "ex_ict" });
  return rows;
}

export function bigBatch(n: number): JevCall[] {
  const boards = ["seek", "linkedin", "indeed", "efinancialcareers", "glassdoor"];
  return Array.from({ length: n }, (_, i) => jevCall({
    id: i + 1, ref_id: String(i + 1), source: boards[i % boards.length] ?? "seek",
    decision: i % 3 === 0 ? "accept" : "reject", deciding_p: 0.95, deciding_question: "ex_ict",
    created_at: new Date(Date.UTC(2026, 9, 25, 0, 0, 0, i * 37)).toISOString(), fit_score: i % 101,
  }));
}
