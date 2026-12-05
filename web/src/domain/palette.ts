import { NAV_ITEMS, type PagePath } from "./nav";

export type PaletteTarget = { to: PagePath; search?: Record<string, string> };
export type PaletteGroup = "Go to" | "Actions" | "Jobs";
export type Command = { id: string; group: PaletteGroup; label: string; hint: string; keywords: string; target: PaletteTarget };

export const ACTIONS: readonly Command[] = [
  { id: "act-new-run", group: "Actions", label: "New run", hint: "Run all: scrape, pack and score", keywords: "start run all scrape",
    target: { to: "/runs", search: { new: "run" } } },
  { id: "act-score-only", group: "Actions", label: "Score only", hint: "Pack and score without a scrape", keywords: "score pack new jobs",
    target: { to: "/runs", search: { new: "score" } } },
  { id: "act-queue", group: "Actions", label: "Open the work queue", hint: "New and Pending review jobs", keywords: "decide triage queue",
    target: { to: "/register", search: { view: "queue" } } },
  { id: "act-follow", group: "Actions", label: "Open follow-ups", hint: "Applied jobs, oldest first", keywords: "follow up applied no reply",
    target: { to: "/register", search: { view: "all", status: "Applied", sort: "applied_at", order: "asc" } } },
  { id: "act-replay", group: "Actions", label: "Replay last run", hint: "On the System map", keywords: "replay animate run map",
    target: { to: "/system-map", search: { replay: "1" } } },
];

export const PAGES: readonly Command[] = NAV_ITEMS.map((n) => ({
  id: `go-${n.icon}`, group: "Go to", label: n.label, hint: "Page", keywords: n.keywords, target: { to: n.to },
}));

export const COMMANDS: readonly Command[] = [...PAGES, ...ACTIONS];

export function matchScore(c: Pick<Command, "label" | "keywords">, query: string): number {
  const q = query.trim().toLowerCase();
  if (!q) return 1;
  const label = c.label.toLowerCase();
  if (label.startsWith(q)) return 3;
  if (label.split(/[\s&-]+/).some((w) => w.startsWith(q))) return 2;
  if (label.includes(q) || c.keywords.toLowerCase().includes(q)) return 1;
  let i = 0;
  for (const ch of label) if (ch === q[i]) i += 1;
  return i === q.length ? 0.5 : 0;
}

export function filterCommands(cmds: readonly Command[], query: string): Command[] {
  return cmds
    .map((c, i) => ({ c, i, s: matchScore(c, query) }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s || a.i - b.i)
    .map((x) => x.c);
}

export function jobCommand(j: { id: string; title: string; company: string; status: string; query: string }): Command {
  return {
    id: `job-${j.id}`, group: "Jobs", label: j.title, hint: `${j.company} · ${j.status}`, keywords: j.company,
    target: { to: "/register", search: { view: "all", q: j.query, job: j.id } },
  };
}

export function moveCursor(i: number, delta: number, n: number): number {
  if (n <= 0) return 0;
  return (((i + delta) % n) + n) % n;
}

export function isPaletteKey(e: { key: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean }): boolean {
  return e.key.toLowerCase() === "k" && (e.ctrlKey || e.metaKey) && !e.altKey;
}
