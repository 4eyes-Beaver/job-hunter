
export type IntakeTone = "ok" | "warn" | "fail" | "quiet";

export function intakeTone(outcome: string): IntakeTone {
  switch (outcome) {
    case "scored":
      return "ok";
    case "registered":
    case "known":
      return "quiet";
    case "rejected":
    case "fetch_failed":
    case "error":
      return "fail";
    default:
      return "warn";
  }
}

export function intakeSummary(outcomes: readonly string[]): string {
  if (!outcomes.length) return "No links were read.";
  const counts = new Map<string, number>();
  for (const o of outcomes) counts.set(o, (counts.get(o) ?? 0) + 1);
  const parts = [...counts].map(([o, n]) => `${n} ${INTAKE_LABEL[o] ?? o}`);
  return `${outcomes.length} ${outcomes.length === 1 ? "link" : "links"}: ${parts.join(", ")}.`;
}

const INTAKE_LABEL: Record<string, string> = {
  scored: "scored",
  registered: "registered, not scored",
  known: "already known",
  rejected: "not read",
  fetch_failed: "fetch failed",
  error: "error",
};
