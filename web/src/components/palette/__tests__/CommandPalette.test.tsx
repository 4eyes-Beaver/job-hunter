// @vitest-environment happy-dom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CommandPaletteView, openPalette, usePaletteHotkey } from "@/components/palette/CommandPalette";
import { COMMANDS, filterCommands, type PaletteTarget } from "@/domain/palette";

function Harness({ onRun }: { onRun: (t: PaletteTarget) => void }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  usePaletteHotkey(setOpen);
  return <CommandPaletteView open={open} onOpenChange={setOpen} query={query} onQuery={setQuery} commands={filterCommands(COMMANDS, query)} onRun={onRun} />;
}

afterEach(cleanup);

describe("command palette", () => {
  it("opens on Ctrl+K and on the header trigger, and closes on Esc", () => {
    render(<Harness onRun={() => undefined} />);
    expect(screen.queryByTestId("palette")).toBeNull();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(screen.getByTestId("palette")).toBeTruthy();
    expect(document.activeElement).toBe(screen.getByTestId("palette-input"));
    fireEvent.keyDown(screen.getByTestId("palette-input"), { key: "Escape" });
    expect(screen.queryByTestId("palette")).toBeNull();
    act(() => openPalette());
    expect(screen.getByTestId("palette")).toBeTruthy();
  });

  it("filters the list as you type and shows an empty line for no match", () => {
    render(<Harness onRun={() => undefined} />);
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    expect(screen.getAllByTestId("palette-item")).toHaveLength(COMMANDS.length);
    fireEvent.change(screen.getByTestId("palette-input"), { target: { value: "score" } });
    const ids = screen.getAllByTestId("palette-item").map((li) => li.getAttribute("data-id"));
    expect(ids).toContain("act-score-only");
    expect(ids.length).toBeLessThan(COMMANDS.length);
    fireEvent.change(screen.getByTestId("palette-input"), { target: { value: "qqqqzz" } });
    expect(screen.getByTestId("palette-empty")).toBeTruthy();
  });

  it("runs the chosen action with Enter, moves with the arrows, and closes", () => {
    const onRun = vi.fn();
    render(<Harness onRun={onRun} />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const input = screen.getByTestId("palette-input");
    fireEvent.change(input, { target: { value: "new run" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onRun).toHaveBeenCalledWith({ to: "/runs", search: { new: "run" } });
    expect(screen.queryByTestId("palette")).toBeNull();

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const again = screen.getByTestId("palette-input");
    fireEvent.change(again, { target: { value: "" } });
    fireEvent.keyDown(again, { key: "ArrowDown" });
    fireEvent.keyDown(again, { key: "Enter" });
    expect(onRun).toHaveBeenLastCalledWith(COMMANDS[1]?.target);
  });
});
