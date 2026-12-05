// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { Facets } from "@/api/types";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AFTER, BEFORE, hourEvents, hourRun } from "@/domain/__tests__/replayFixture";
import { DEFAULT_REPLAY_MS } from "@/domain/replay";
import { updateSettings } from "@/lib/settings";
import { NODES } from "@/domain/systemMap";
import { SystemMapView } from "@/routes/system-map/SystemMapView";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  updateSettings({ replaySpeed: DEFAULT_REPLAY_MS });
});
const fakeClock = () => vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance", "setTimeout", "clearTimeout"] });

const nodeEl = (id: string): Element => {
  const el = screen.getAllByTestId("map-node").find((n) => n.getAttribute("data-node") === id);
  if (!el) throw new Error(`no node ${id}`);
  return el;
};
const count = (id: string): string => nodeEl(id).querySelector("[data-testid=map-node-count]")?.textContent ?? "";
const mode = (): string | null => screen.getByTestId("system-map").getAttribute("data-replay");
const facets: Facets = {
  total: 0, by_status: { ...BEFORE, "Pending Review": 99 }, by_board: { efinancialcareers: 876 }, by_lane: {}, by_category: {}, by_decision: {}, by_tier: {},
};
const data = { run: hourRun, facets };

describe("system map", () => {
  it("draws one node per registry entry, with '-' for a field the API lacks", () => {
    render(<SystemMapView data={{}} events={[]} reducedMotion={false} onNavigate={() => undefined} />);
    expect(screen.getAllByTestId("map-node").map((n) => n.getAttribute("data-node"))).toEqual(NODES.map((n) => n.id));
    expect(count("roster")).toContain("-");
    expect(screen.getByTestId("map-replay").hasAttribute("disabled")).toBe(true);
  });

  it("shows a short label with the full name in the tooltip and aria-label", () => {
    render(<SystemMapView data={data} events={[]} reducedMotion={false} onNavigate={() => undefined} />);
    const efc = nodeEl("efinancialcareers");
    const label = efc.querySelector("[data-testid=map-node-label]");
    expect(label?.textContent).toBe("EFCareer");
    expect(label?.getAttribute("title")).toBe("eFinancialCareers");
    expect(efc.getAttribute("aria-label")).toMatch(/^eFinancialCareers: 876\./);
  });

  it("plays a 1 h run in 10 s: the clock, lamps and counts move in proportion, then end on the run's counts", () => {
    vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance", "setTimeout", "clearTimeout"] });
    render(<SystemMapView data={data} events={hourEvents()} reducedMotion={false} onNavigate={() => undefined} />);
    expect(count("pending")).toBe("99");
    fireEvent.keyDown(window, { key: "r" });
    expect(mode()).toBe("playing");
    act(() => { vi.advanceTimersByTime(5_300); });
    expect(screen.getByTestId("map-clock").textContent).toMatch(/^00:31:4\d of 01:00:00$/);
    expect(nodeEl("scrape").getAttribute("data-lamp")).toBe("done");
    expect(nodeEl("lane1").getAttribute("data-lamp")).toBe("running");
    const mid = Number(count("pending"));
    expect(mid).toBeGreaterThanOrEqual(BEFORE["Pending Review"]);
    expect(mid).toBeLessThan(AFTER["Pending Review"]);
    act(() => { vi.advanceTimersByTime(DEFAULT_REPLAY_MS); });
    expect(mode()).toBe("done");
    expect(count("pending")).toBe(String(AFTER["Pending Review"]));
    expect(screen.getByTestId("map-clock").textContent).toBe("01:00:00 of 01:00:00");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(mode()).toBe("live");
    expect(count("pending")).toBe("99");
  });

  it("pauses, scrubs and restarts", () => {
    vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance", "setTimeout", "clearTimeout"] });
    render(<SystemMapView data={data} events={hourEvents()} reducedMotion={false} onNavigate={() => undefined} />);
    fireEvent.click(screen.getByTestId("map-play"));
    act(() => { vi.advanceTimersByTime(2_000); });
    fireEvent.click(screen.getByTestId("map-pause"));
    expect(mode()).toBe("paused");
    const clock = screen.getByTestId("map-clock").textContent;
    act(() => { vi.advanceTimersByTime(2_000); });
    expect(screen.getByTestId("map-clock").textContent).toBe(clock);
    fireEvent.change(screen.getByTestId("map-scrubber"), { target: { value: "2500" } });
    expect(screen.getByTestId("map-clock").textContent).toBe("00:15:00 of 01:00:00");
    fireEvent.click(screen.getByTestId("map-restart"));
    expect(mode()).toBe("playing");
    expect(screen.getByTestId("map-clock").textContent).toBe("00:00:00 of 01:00:00");
  });

  it("plays for 10 s of wall clock by default, also for a short run with few events and under reduced motion", () => {
    fakeClock();
    render(<SystemMapView data={data} events={hourEvents().slice(0, 3)} reducedMotion onNavigate={() => undefined} />);
    fireEvent.click(screen.getByTestId("map-replay"));
    expect(mode()).toBe("playing");
    act(() => { vi.advanceTimersByTime(500); });
    expect(mode()).toBe("playing");
    act(() => { vi.advanceTimersByTime(9_000); });
    expect(mode()).toBe("playing");
    act(() => { vi.advanceTimersByTime(600); });
    expect(mode()).toBe("done");
  });

  it("the speed picker is collapsed on 10 s, opens to 5 s / 10 s / 20 s, and a change keeps the position", () => {
    fakeClock();
    render(<SystemMapView data={data} events={hourEvents()} reducedMotion={false} onNavigate={() => undefined} />);
    const toggle = screen.getByTestId("map-speed-toggle");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(toggle.textContent).toContain("10 s");
    expect(screen.queryByTestId("map-speed-5s")).toBeNull();
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getAllByRole("radio").map((r) => r.textContent)).toEqual(["5 s", "10 s", "20 s"]);
    expect(screen.getByTestId("map-speed-10s").getAttribute("aria-checked")).toBe("true");
    fireEvent.click(screen.getByTestId("map-speed-toggle"));
    expect(screen.queryByTestId("map-speed-5s")).toBeNull();

    fireEvent.click(screen.getByTestId("map-play"));
    act(() => { vi.advanceTimersByTime(5_000); });
    expect(screen.getByTestId("map-clock").textContent).toMatch(/^00:(29:5\d|30:0\d) of 01:00:00$/);
    fireEvent.click(screen.getByTestId("map-speed-toggle"));
    fireEvent.click(screen.getByTestId("map-speed-20s"));
    expect(screen.queryByTestId("map-speed-5s")).toBeNull();
    expect(screen.getByTestId("map-speed-toggle").textContent).toContain("20 s");
    expect(screen.getByTestId("map-clock").textContent).toMatch(/^00:(29:5\d|30:0\d) of 01:00:00$/);
    expect(mode()).toBe("playing");
    act(() => { vi.advanceTimersByTime(5_000); });
    expect(screen.getByTestId("map-clock").textContent).toMatch(/^00:(44:5\d|45:0\d) of 01:00:00$/);
    act(() => { vi.advanceTimersByTime(4_800); });
    expect(mode()).toBe("playing");
    act(() => { vi.advanceTimersByTime(400); });
    expect(mode()).toBe("done");
  });

  it("5 s: the whole replay takes 5 s", () => {
    fakeClock();
    render(<SystemMapView data={data} events={hourEvents()} reducedMotion={false} onNavigate={() => undefined} />);
    fireEvent.click(screen.getByTestId("map-speed-toggle"));
    fireEvent.click(screen.getByTestId("map-speed-5s"));
    fireEvent.click(screen.getByTestId("map-play"));
    act(() => { vi.advanceTimersByTime(4_800); });
    expect(mode()).toBe("playing");
    act(() => { vi.advanceTimersByTime(400); });
    expect(mode()).toBe("done");
  });

  it("the step buttons walk through the console lines", () => {
    render(<SystemMapView data={data} events={hourEvents()} reducedMotion onNavigate={() => undefined} />);
    fireEvent.click(screen.getByTestId("map-step-next"));
    expect(mode()).toBe("paused");
    const current = () => screen.getAllByTestId("map-console-line").findIndex((l) => l.getAttribute("aria-current") === "step");
    const first = current();
    fireEvent.click(screen.getByTestId("map-step-next"));
    expect(current()).toBeGreaterThan(first);
  });

  it("tags a run without replay times as an estimated timeline", () => {
    render(<SystemMapView data={data} events={[]} reducedMotion={false} onNavigate={() => undefined} />);
    expect(screen.getByTestId("map-estimated").textContent).toBe("estimated timeline");
    expect(screen.getAllByTestId("map-console-line").every((l) => l.textContent?.includes("est."))).toBe(true);
  });

  it("a node click opens the side panel, and its link navigates to the filtered view", () => {
    const onNavigate = vi.fn();
    render(<SystemMapView data={data} events={hourEvents()} reducedMotion={false} onNavigate={onNavigate} />);
    expect(screen.queryByTestId("map-side")).toBeNull();
    fireEvent.click(nodeEl("seek"));
    expect(screen.getByTestId("map-side")).toBeTruthy();
    fireEvent.click(screen.getByTestId("map-side-link"));
    expect(onNavigate).toHaveBeenCalledWith(expect.objectContaining({ to: "/register", search: { view: "all", board: "seek" } }));
    fireEvent.click(screen.getByTestId("map-side-close"));
    expect(screen.queryByTestId("map-side")).toBeNull();
  });
});
