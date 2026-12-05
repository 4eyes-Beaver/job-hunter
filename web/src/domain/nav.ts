export type PagePath = "/" | "/register" | "/runs" | "/scoring" | "/history" | "/system-map" | "/analytics" | "/settings";
export type NavIcon = "dashboard" | "register" | "runs" | "scoring" | "history" | "map" | "analytics" | "settings";

export type NavItem = { to: PagePath; label: string; icon: NavIcon; keywords: string };
export type NavGroup = { group: "Work" | "Pipeline" | "Insight" | "System"; items: readonly NavItem[] };

export const NAV: readonly NavGroup[] = [
  { group: "Work", items: [
    { to: "/", label: "Dashboard", icon: "dashboard", keywords: "today home decide unblock follow up" },
    { to: "/register", label: "Job register", icon: "register", keywords: "jobs table queue drawer" },
  ] },
  { group: "Pipeline", items: [
    { to: "/runs", label: "Runs", icon: "runs", keywords: "pipeline scrape log resume" },
    { to: "/scoring", label: "Scoring & eval", icon: "scoring", keywords: "jev eval precision recall preflight" },
    { to: "/history", label: "JEV history", icon: "history", keywords: "calls verdict reason replay" },
    { to: "/system-map", label: "System map", icon: "map", keywords: "graph flow dag nodes replay" },
  ] },
  { group: "Insight", items: [{ to: "/analytics", label: "Analytics", icon: "analytics", keywords: "impact funnel reply rate tracker" }] },
  { group: "System", items: [{ to: "/settings", label: "Settings", icon: "settings", keywords: "theme lock unlock api" }] },
];

export const NAV_ITEMS: readonly NavItem[] = NAV.flatMap((g) => g.items);
