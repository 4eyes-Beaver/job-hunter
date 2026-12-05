import type { Criterion, Decision, Evidence } from "@/api/types";

const LABELS: Record<string, string> = {
  t1: "Evaluate operating model",
  t2: "Observe or interview staff",
  t3: "Solve organisational problems",
  t4: "Work study of own methods",
  t5: "Process maps and procedures",
  t6: "Recommend method changes",
  t7: "Embed approved changes",
  t8: "Procedure compliance review",
  ex_ict: "ICT business analysis",
  ex_engineer: "Engineering",
  ex_product: "Product management",
  ex_manager: "Runs a function",
  ex_consult: "External consulting",
  ex_line_manager: "Line manager",
};

export function criterionLabel(c: Pick<Criterion, "id" | "question">): string {
  return LABELS[c.id] ?? c.question;
}

export function decisionWord(d: Decision | null): string {
  switch (d) {
    case "accept": return "Accept";
    case "reject": return "Reject";
    case "unknown": return "Unknown";
    case null: return "Not scored";
  }
}

const FAMILY: Record<string, string> = {
  methods_process_improvement: "Methods and process improvement",
  operations_business_analysis: "Operations business analysis",
};
export const familyLabel = (f: string): string => FAMILY[f] ?? f.replaceAll("_", " ");

export function verdictText(d: Decision | null, ev: Evidence | null): { headline: string; detail: string } {
  if (!ev) return { headline: decisionWord(d), detail: d ? "No duty evidence stored for this row." : "This row has no JEV score yet." };
  const met = ev.core.filter((c) => c.met).length;
  const ctx = ev.context.filter((c) => c.met).length;
  const hits = ev.disqualifiers.filter((c) => c.met).map(criterionLabel);
  const core = `${met} of ${ev.core.length} core duties met (needs ${ev.min_core})`;
  const parts = [`${ctx} of ${ev.context.length} context duties met`];
  if (hits.length) parts.push(`disqualified by ${hits.join(", ")}`);
  if (ev.family && ev.family_allowed === false) parts.push(`role family “${familyLabel(ev.family)}” is outside scope`);
  return { headline: `${decisionWord(d)}: ${core}`, detail: sentence(parts.join("; ")) };
}

const sentence = (s: string): string => (s ? s[0]?.toUpperCase() + s.slice(1) + "." : "");

export const pct = (p: number | null): string => (p === null ? "–" : p.toFixed(2));
