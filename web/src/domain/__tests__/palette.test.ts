import { describe, expect, it } from "vitest";
import { ACTIONS, COMMANDS, filterCommands, isPaletteKey, jobCommand, matchScore, moveCursor } from "@/domain/palette";
import { NAV_ITEMS } from "@/domain/nav";

describe("palette commands", () => {
  it("has one Go to command per page in the sidebar, and only actions the app has", () => {
    expect(COMMANDS.filter((c) => c.group === "Go to").map((c) => c.target.to)).toEqual(NAV_ITEMS.map((n) => n.to));
    expect(ACTIONS.map((a) => a.id)).toEqual(["act-new-run", "act-score-only", "act-queue", "act-follow", "act-replay"]);
    expect(ACTIONS.find((a) => a.id === "act-new-run")?.target).toEqual({ to: "/runs", search: { new: "run" } });
    expect(ACTIONS.find((a) => a.id === "act-score-only")?.target).toEqual({ to: "/runs", search: { new: "score" } });
  });
  it("puts a prefix match before a word match before a contains match", () => {
    expect(matchScore({ label: "Runs", keywords: "" }, "ru")).toBe(3);
    expect(matchScore({ label: "Score only", keywords: "" }, "on")).toBe(2);
    expect(matchScore({ label: "Analytics", keywords: "" }, "lyt")).toBe(1);
    expect(matchScore({ label: "Runs", keywords: "" }, "zz")).toBe(0);
  });
  it("filters on label and keywords and keeps all commands for an empty query", () => {
    expect(filterCommands(COMMANDS, "")).toHaveLength(COMMANDS.length);
    const sys = filterCommands(COMMANDS, "system");
    expect(sys[0]?.target.to).toBe("/system-map");
    expect(filterCommands(COMMANDS, "qqqqzz")).toEqual([]);
  });
  it("opens a job in the register drawer by search", () => {
    const c = jobCommand({ id: "seek|123", title: "Risk analyst", company: "ANZ", status: "Apply", query: "risk" });
    expect(c.group).toBe("Jobs");
    expect(c.target).toEqual({ to: "/register", search: { view: "all", q: "risk", job: "seek|123" } });
  });
  it("wraps the cursor and knows the hotkey", () => {
    expect(moveCursor(0, -1, 4)).toBe(3);
    expect(moveCursor(3, 1, 4)).toBe(0);
    expect(moveCursor(0, 1, 0)).toBe(0);
    expect(isPaletteKey({ key: "k", ctrlKey: true, metaKey: false, altKey: false })).toBe(true);
    expect(isPaletteKey({ key: "K", ctrlKey: false, metaKey: true, altKey: false })).toBe(true);
    expect(isPaletteKey({ key: "k", ctrlKey: false, metaKey: false, altKey: false })).toBe(false);
    expect(isPaletteKey({ key: "k", ctrlKey: true, metaKey: false, altKey: true })).toBe(false);
  });
});
