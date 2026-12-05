// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { bigBatch, mixedBatch } from "@/domain/__tests__/jevFlowFixture";
import { DEFAULT_REPLAY_MS } from "@/domain/replay";
import { updateSettings } from "@/lib/settings";
import { JevFlow } from "@/routes/history/JevFlow";

vi.mock("@/api/queries", () => ({
  useJobLanes: () => ({
    data: { lanes: new Map([["https://x|1", "AI Enablement"], ["https://x|6", "procedures"]]), total: 2, loaded: 2 },
    isError: false, isPending: false,
  }),
}));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  updateSettings({ replaySpeed: DEFAULT_REPLAY_MS });
});
const fakeClock = () => vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance", "setTimeout", "clearTimeout"] });
const view = (reducedMotion = false, calls = mixedBatch()) =>
  render(<JevFlow calls={calls} threshold={0.55} kind="ad" runId="20261025_005048_667b" reducedMotion={reducedMotion} />);
const count = (r: string): number => Number(screen.getByTestId(`flow-count-${r}`).getAttribute("data-value"));
const counts = () => ({ accept: count("accept"), borderline: count("borderline"), reject: count("reject"), unknown: count("unknown") });
const mode = (): string | null => screen.getByTestId("flow-stage").getAttribute("data-mode");

function playTime(): number {
  fireEvent.click(screen.getByTestId("flow-play"));
  let ms = 0;
  while (mode() !== "done" && ms < 60_000) {
    act(() => { vi.advanceTimersByTime(50); });
    ms += 50;
  }
  return ms;
}

describe("batch flow", () => {
  it("draws one box per board with its calls, the JEV hub, and every result box", () => {
    view();
    expect(screen.getAllByTestId("flow-board").map((b) => [b.getAttribute("data-key"), within(b).getByTestId("flow-board-count").textContent]))
      .toEqual([["indeed", "5"], ["seek", "3"], ["linkedin", "2"]]);
    expect(screen.getByTestId("flow-hub")).toBeTruthy();
    expect(screen.getAllByTestId("flow-result").map((b) => b.getAttribute("data-key"))).toEqual(["accept", "borderline", "reject", "unknown"]);
    expect(counts()).toEqual({ accept: 0, borderline: 0, reject: 0, unknown: 0 });
    expect(screen.getByTestId("flow-hub").getAttribute("aria-label")).toBe("JEV: 0 of 10 decided");
    expect(screen.getByTestId("flow-hub").textContent).toContain("0 in flight");
  });

  it("plays in 10 s of wall-clock time by default and ends on the batch totals", () => {
    fakeClock();
    view();
    expect(screen.getByTestId("flow-speed-toggle").textContent).toContain("10 s");
    fireEvent.click(screen.getByTestId("flow-play"));
    act(() => { vi.advanceTimersByTime(5_000); });
    expect(mode()).toBe("playing");
    const mid = Object.values(counts()).reduce((a, b) => a + b, 0);
    expect(mid).toBeGreaterThan(0);
    expect(mid).toBeLessThan(10);
    expect(screen.getByTestId("flow-clock").textContent).toMatch(/^5\.\d s of 10 s$/);
    act(() => { vi.advanceTimersByTime(5_100); });
    expect(mode()).toBe("done");
    expect(counts()).toEqual({ accept: 3, borderline: 2, reject: 4, unknown: 1 });
    expect(screen.getByTestId("flow-progress").textContent).toBe("10 of 10 decided");
  });

  it.each([[5, 5_000], [10, 10_000], [20, 20_000]] as const)("the %i s speed plays the batch in %i ms", (s, want) => {
    fakeClock();
    view();
    fireEvent.click(screen.getByTestId("flow-speed-toggle"));
    fireEvent.click(screen.getByTestId(`flow-speed-${s}s`));
    const ms = playTime();
    expect(ms).toBeGreaterThanOrEqual(want);
    expect(ms).toBeLessThanOrEqual(want + 100);
    expect(counts()).toEqual({ accept: 3, borderline: 2, reject: 4, unknown: 1 });
  });

  it("the speed picker is collapsed, opens to 5/10/20 s, and closes after a pick", () => {
    view();
    const toggle = screen.getByTestId("flow-speed-toggle");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByTestId("flow-speed-5s")).toBeNull();
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("radiogroup", { name: "Replay speed" })).toBeTruthy();
    expect(screen.getByTestId("flow-speed-10s").getAttribute("aria-checked")).toBe("true");
    fireEvent.click(screen.getByTestId("flow-speed-20s"));
    expect(screen.queryByTestId("flow-speed-5s")).toBeNull();
    expect(toggle.textContent).toContain("20 s");
  });

  it("a speed change while playing keeps the same share of the replay", () => {
    fakeClock();
    view();
    fireEvent.click(screen.getByTestId("flow-play"));
    act(() => { vi.advanceTimersByTime(5_000); });
    fireEvent.click(screen.getByTestId("flow-speed-toggle"));
    fireEvent.click(screen.getByTestId("flow-speed-20s"));
    expect(screen.getByTestId("flow-clock").textContent).toMatch(/^10\.\d s of 20 s$/);
    act(() => { vi.advanceTimersByTime(10_100); });
    expect(mode()).toBe("done");
  });

  it("under reduced motion it still plays on the wall clock (no jump to the end)", () => {
    fakeClock();
    view(true);
    expect(screen.getByTestId("flow-stage").hasAttribute("data-reduced")).toBe(true);
    fireEvent.click(screen.getByTestId("flow-play"));
    act(() => { vi.advanceTimersByTime(3_000); });
    expect(mode()).toBe("playing");
    expect(screen.getByTestId("flow-clock").textContent).toMatch(/^3\.\d s of 10 s$/);
    act(() => { vi.advanceTimersByTime(7_100); });
    expect(mode()).toBe("done");
    expect(counts()).toEqual({ accept: 3, borderline: 2, reject: 4, unknown: 1 });
  });

  it("pause, scrubber and restart", () => {
    fakeClock();
    view();
    fireEvent.click(screen.getByTestId("flow-play"));
    act(() => { vi.advanceTimersByTime(2_000); });
    fireEvent.click(screen.getByTestId("flow-pause"));
    expect(mode()).toBe("paused");
    fireEvent.change(screen.getByTestId("flow-scrubber"), { target: { value: "10000" } });
    expect(mode()).toBe("done");
    expect(counts()).toEqual({ accept: 3, borderline: 2, reject: 4, unknown: 1 });
    fireEvent.click(screen.getByTestId("flow-restart"));
    expect(mode()).toBe("playing");
    expect(Object.values(counts()).reduce((a, b) => a + b, 0)).toBe(0);
  });

  it("the stream log and panels show the batch, synced with the stage", () => {
    fakeClock();
    view();
    expect(screen.queryAllByTestId("flow-log-line")).toHaveLength(0);
    playTime();
    expect(screen.getAllByTestId("flow-log-line")).toHaveLength(10);
    expect(screen.getByTestId("flow-total").textContent).toBe("10");
    expect(screen.getByTestId("flow-total-borderline").getAttribute("data-n")).toBe("2");
    expect(screen.getAllByTestId("flow-by-board-row").map((r) => r.getAttribute("data-key"))).toEqual(["indeed", "seek", "linkedin"]);
    expect(screen.getAllByTestId("flow-by-lane-row").map((r) => r.getAttribute("data-key"))).toEqual(["(not in register)", "AI Enablement", "procedures"]);
    expect(screen.getByTestId("flow-scores-missing").textContent).toContain("1 call(s)");
  });

  it("a 3000-call batch ends on its totals in 10 s", () => {
    fakeClock();
    view(false, bigBatch(3000));
    expect(playTime()).toBeLessThanOrEqual(10_100);
    expect(count("accept") + count("reject")).toBe(3000);
    expect(screen.getByTestId("flow-progress").textContent).toBe("3000 of 3000 decided");
  });
});
