import { createRootRoute, createRoute, createRouter } from "@tanstack/react-router";
import { AppShell } from "@/components/AppShell";
import { AnalyticsPage } from "@/routes/AnalyticsPage";
import { CallPage, JobCallsRedirect } from "@/routes/history/CallPage";
import { HistoryPage } from "@/routes/history/HistoryPage";
import { DashboardPage } from "@/routes/DashboardPage";
import { RegisterPage } from "@/routes/register/RegisterPage";
import { RunsPage } from "@/routes/RunsPage";
import { ScoringPage } from "@/routes/ScoringPage";
import { SettingsPage } from "@/routes/SettingsPage";
import { SystemMapPage } from "@/routes/system-map/SystemMapPage";

const root = createRootRoute({ component: AppShell });

const register = createRoute({
  getParentRoute: () => root,
  path: "/register",
  component: RegisterPage,
  validateSearch: (raw: Record<string, unknown>): Record<string, unknown> => raw,
});

const rawSearch = (raw: Record<string, unknown>): Record<string, unknown> => raw;

const tree = root.addChildren([
  createRoute({ getParentRoute: () => root, path: "/", component: DashboardPage }),
  register,
  createRoute({ getParentRoute: () => root, path: "/runs", component: RunsPage, validateSearch: rawSearch }),
  createRoute({ getParentRoute: () => root, path: "/scoring", component: ScoringPage }),
  createRoute({ getParentRoute: () => root, path: "/history", component: HistoryPage, validateSearch: rawSearch }),
  createRoute({ getParentRoute: () => root, path: "/history/$callId", component: CallPage, validateSearch: rawSearch }),
  createRoute({ getParentRoute: () => root, path: "/history/job/$refId", component: JobCallsRedirect }),
  createRoute({ getParentRoute: () => root, path: "/system-map", component: SystemMapPage, validateSearch: rawSearch }),
  createRoute({ getParentRoute: () => root, path: "/analytics", component: AnalyticsPage }),
  createRoute({ getParentRoute: () => root, path: "/settings", component: SettingsPage }),
]);

export const router = createRouter({ routeTree: tree, defaultPreload: "intent" });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
