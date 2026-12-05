import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { StatusCounts } from "@/api/types";
import { StatusChipsView } from "@/components/StatusChips";
import { STATUS_MEANING } from "@/domain/status";
import { chipTotal, statusChips } from "@/domain/statusCounts";
import { toQuery, parseRegisterSearch, VIEWS } from "@/domain/filters";

const restored: StatusCounts = {
  total: 12885,
  statuses: [
    { status: "Passed", count: 6566 }, { status: "Skip", count: 6212 }, { status: "Applied", count: 35 },
    { status: "Rejected", count: 28 }, { status: "New", count: 23 }, { status: "Pending Review", count: 11 },
    { status: "No Reply after applied", count: 9 }, { status: "Interview", count: 1 },
  ],
};

describe("Status chips", () => {
  it("list every status and add up to All", () => {
    const chips = statusChips(restored);
    expect(chips.map((c) => c.status)).toEqual([
      "New", "Skip", "Pending Review", "Passed", "Applied", "Interview", "Rejected", "No Reply after applied"]);
    expect(chips.reduce((n, c) => n + c.count, 0)).toBe(12885);
    expect(chipTotal(restored)).toEqual({ sum: 12885, gap: 0 });
  });

  it("the grouped views alone miss Skip and No Reply, which is why they never summed to All", () => {
    const by = Object.fromEntries(restored.statuses.map((s) => [s.status, s.count]));
    const grouped = VIEWS.filter((v) => v.id !== "all").flatMap((v) => v.statuses).reduce((n, st) => n + (by[st] ?? 0), 0);
    expect(grouped).toBe(6664);
    expect(restored.total - grouped).toBe(6212 + 9);
    expect([by.Skip, by["No Reply after applied"]]).toEqual([6212, 9]);
  });

  it("keeps a status the UI does not know, so the sum still matches", () => {
    const odd = { total: 3, statuses: [{ status: "New", count: 2 }, { status: "Archived", count: 1 }] };
    const html = renderToStaticMarkup(<StatusChipsView counts={odd} onPick={() => {}} />);
    expect(html).toContain('data-testid="status-archived"');
    expect(html).not.toContain("status-chips-gap");
  });

  it("each status chip shows its one meaning on hover", () => {
    const html = renderToStaticMarkup(<StatusChipsView counts={{ total: 3, statuses: [{ status: "Skip", count: 2 }, { status: "Passed", count: 1 }] }} onPick={() => {}} />);
    expect(html).toContain(`title="${STATUS_MEANING.Skip}"`);
    expect(html).toContain(`title="${STATUS_MEANING.Passed}"`);
  });

  it("warns when the counts do not add up", () => {
    const html = renderToStaticMarkup(<StatusChipsView counts={{ total: 5, statuses: [{ status: "New", count: 2 }]}} onPick={() => {}} />);
    expect(html).toContain("The statuses add up to 2, not 5.");
  });

  it("marks the picked status and filters the register by it exactly", () => {
    const html = renderToStaticMarkup(<StatusChipsView counts={restored} selected={["Skip"]} onPick={() => {}} />);
    expect(html).toMatch(/aria-pressed="true"[^>]*data-testid="status-skip"/);
    const s = parseRegisterSearch({ view: "all", status: "Skip,Bogus" });
    expect(s.status).toEqual(["Skip"]);
    expect(toQuery(s).status).toEqual(["Skip"]);
    expect(toQuery(parseRegisterSearch({ view: "queue" })).status).toEqual(["New", "Pending Review"]);
  });
});
