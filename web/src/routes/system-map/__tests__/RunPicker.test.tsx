// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Run } from "@/api/types";
import { RunPicker } from "@/routes/system-map/RunPicker";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const run = (i: number, o: Partial<Run> = {}): Run => {
  const start = new Date(Date.parse("2026-10-26T09:00:00Z") - i * 86_400_000).toISOString();
  return {
    run_id: `r${String(i).padStart(2, "0")}`, state: i === 3 ? "failed" : "done", owner_alive: false, started_at: start, updated_at: start, finished_at: start,
    error: null, failed_step: null, options: { categories: i % 4 === 0 ? [] : ["risk"] }, promoted_no_reply: 0, streams: {}, packs: [], packed_jobs: 0,
    scoring: null, health: null, checks_warn: 0, checks_fail: 0, ...o,
  };
};
const recent = Array.from({ length: 20 }, (_, i) => run(i));
const ids = () => screen.queryAllByTestId("run-picker-option").map((o) => o.getAttribute("data-run"));

function setup(found?: Run[]) {
  const onPick = vi.fn();
  const onQuery = vi.fn();
  render(<RunPicker recent={recent} found={found} searching={false} onQuery={onQuery} picked={recent[0]} onPick={onPick} />);
  fireEvent.click(screen.getByTestId("run-picker"));
  return { onPick, onQuery, input: screen.getByTestId("run-picker-input") };
}

describe("run picker", () => {
  it("lists the 10 newest runs when nothing is typed", () => {
    setup();
    expect(ids()).toEqual(recent.slice(0, 10).map((r) => r.run_id));
    expect(screen.getByTestId("run-picker").getAttribute("aria-expanded")).toBe("true");
  });

  it("typing searches every run: the server's matches and the loaded ones", () => {
    vi.useFakeTimers();
    const old = run(40);
    const { input, onQuery } = setup([old]);
    fireEvent.change(input, { target: { value: "failed" } });
    expect(ids()).toEqual(["r03"]);
    fireEvent.change(input, { target: { value: "score only" } });
    expect(ids()).toEqual(["r00", "r04", "r08", "r12", "r16", "r40"]);
    act(() => { vi.advanceTimersByTime(300); });
    expect(onQuery).toHaveBeenLastCalledWith("score only");
    fireEvent.change(input, { target: { value: "zzz" } });
    expect(screen.getByTestId("run-picker-empty")).toBeTruthy();
  });

  it("arrow keys move, Enter picks and closes, Esc closes", () => {
    const { input, onPick } = setup();
    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "ArrowDown" });
    expect(input.getAttribute("aria-activedescendant")).toMatch(/r02$/);
    fireEvent.keyDown(input, { key: "ArrowUp" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onPick).toHaveBeenCalledWith(expect.objectContaining({ run_id: "r01" }));
    expect(screen.queryByTestId("run-picker-panel")).toBeNull();
    fireEvent.click(screen.getByTestId("run-picker"));
    fireEvent.keyDown(screen.getByTestId("run-picker-input"), { key: "Escape" });
    expect(screen.queryByTestId("run-picker-panel")).toBeNull();
  });
});
