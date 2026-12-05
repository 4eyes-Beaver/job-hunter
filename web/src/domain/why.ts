
export type WhyInput = { reason: string | null | undefined; fsRoster?: boolean | null; fitLevel?: number | null };

export function shortReason(reason: string | null | undefined, max = 60): string | null {
  const text = (reason ?? "").replace(/\s+/g, " ").trim();
  if (!text) return null;
  const first = (text.split(/[;.](\s|$)/)[0] ?? text).trim();
  if (first.length <= max) return first;
  const cut = first.slice(0, max);
  const edge = cut.lastIndexOf(" ");
  return `${(edge > max / 2 ? cut.slice(0, edge) : cut).trimEnd()}…`;
}

export function whyParts(i: WhyInput): string[] {
  const parts: string[] = [];
  const r = shortReason(i.reason);
  if (r) parts.push(r);
  if (i.fsRoster === true) parts.push("on roster");
  if (i.fsRoster === false) parts.push("not on roster");
  if (typeof i.fitLevel === "number") parts.push(`fit ${i.fitLevel}`);
  return parts;
}

export const whyLine = (i: WhyInput): string => whyParts(i).join(" · ");
