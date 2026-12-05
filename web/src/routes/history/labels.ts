import { criterionLabel } from "@/domain/jev";

const EXTRA: Record<string, string> = { family: "Role family", fs: "Financial services employer" };

export function questionLabel(id: string): string {
  const t = /^anzsco_(t\d)$/.exec(id)?.[1];
  if (t) return `${t.toUpperCase()} ${criterionLabel({ id: t, question: t })}`;
  return EXTRA[id] ?? criterionLabel({ id, question: id.replaceAll("_", " ") });
}
