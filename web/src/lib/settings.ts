import { useSyncExternalStore } from "react";
import { DEFAULT_REPLAY_MS, parseReplaySpeed, type ReplaySpeed } from "@/domain/replay";

export type Theme = "dark" | "light";
export type Density = "compact" | "comfortable";
export type ColumnId =
  | "status" | "tier" | "anzsco" | "fit" | "jev" | "role" | "why" | "board" | "lane" | "location" | "first_seen";

export const ALL_COLUMNS: readonly ColumnId[] = [
  "status", "tier", "anzsco", "fit", "jev", "role", "why", "board", "lane", "location", "first_seen",
];

export type SavedView = { name: string; search: string };

export type Settings = {
  apiBase: string;
  theme: Theme;
  density: Density;
  drawerWidth: number;
  columns: ColumnId[];
  savedViews: SavedView[];
  replaySpeed: ReplaySpeed;
};

export const DRAWER_MIN = 360;
export const DRAWER_MAX = 560;

export const DEFAULTS: Settings = {
  apiBase: import.meta.env.VITE_API_BASE_URL ?? "",
  theme: "dark",
  density: "compact",
  drawerWidth: 440,
  columns: ["status", "tier", "anzsco", "fit", "jev", "role", "why", "board", "lane", "first_seen"],
  savedViews: [],
  replaySpeed: DEFAULT_REPLAY_MS,
};

const KEY = "job-ops.settings.v1";

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const isColumn = (v: unknown): v is ColumnId =>
  typeof v === "string" && ALL_COLUMNS.some((c) => c === v);

export function clampDrawer(n: number): number {
  return Math.min(DRAWER_MAX, Math.max(DRAWER_MIN, Math.round(n)));
}

export function parseSettings(raw: unknown): Settings {
  if (!isRecord(raw)) return DEFAULTS;
  const views = Array.isArray(raw.savedViews)
    ? raw.savedViews.flatMap((v): SavedView[] =>
        isRecord(v) && typeof v.name === "string" && typeof v.search === "string"
          ? [{ name: v.name, search: v.search }]
          : [],
      )
    : DEFAULTS.savedViews;
  const stored = Array.isArray(raw.columns) ? raw.columns.filter(isColumn) : DEFAULTS.columns;
  const base = stored.length ? stored : DEFAULTS.columns;
  const withTier: ColumnId[] = raw.tierColumn === true || base.includes("tier") ? base : [...base, "tier"];
  const cols: ColumnId[] = raw.whyColumn === true || withTier.includes("why") ? withTier : [...withTier, "why"];
  return {
    apiBase: typeof raw.apiBase === "string" ? raw.apiBase : DEFAULTS.apiBase,
    theme: raw.theme === "light" || raw.theme === "dark" ? raw.theme : DEFAULTS.theme,
    density:
      raw.density === "comfortable" || raw.density === "compact" ? raw.density : DEFAULTS.density,
    drawerWidth: typeof raw.drawerWidth === "number" ? clampDrawer(raw.drawerWidth) : DEFAULTS.drawerWidth,
    columns: cols,
    savedViews: views,
    replaySpeed: parseReplaySpeed(raw.replaySpeed),
  };
}

function read(): Settings {
  try {
    const text = localStorage.getItem(KEY);
    return text ? parseSettings(JSON.parse(text)) : DEFAULTS;
  } catch {
    return DEFAULTS;
  }
}

let current: Settings = typeof localStorage === "undefined" ? DEFAULTS : read();
const listeners = new Set<() => void>();

export function getSettings(): Settings {
  return current;
}

export function updateSettings(patch: Partial<Settings>): void {
  current = { ...current, ...patch };
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...current, tierColumn: true, whyColumn: true }));
    // eslint-disable-next-line no-empty
  } catch {
  }
  applyTheme(current.theme);
  listeners.forEach((l) => l());
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
}

function subscribe(l: () => void): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

export function useSettings(): Settings {
  return useSyncExternalStore(subscribe, getSettings, getSettings);
}
