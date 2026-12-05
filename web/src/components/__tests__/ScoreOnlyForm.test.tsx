import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { PackPreview } from "@/api/types";
import { ScoreOnlyForm, type ScoreOnlyFormProps } from "@/components/ScoreOnlyForm";
import { isScoreOnly, previewText, runStatuses, SCORE_ONLY_DEFAULT, scoreOnlyBody } from "@/domain/runs";

const preview = (p: Partial<PackPreview> = {}): PackPreview => ({
  statuses: ["New"], to_pack: 3, with_status: 113, in_waiting_packs: 0, max_jobs: 3,
  scorable: ["New", "Apply", "Watch"], locked: ["Passed"], ...p,
});

function html(props: Partial<ScoreOnlyFormProps> = {}) {
  const doc = renderToStaticMarkup(
    <ScoreOnlyForm statuses={SCORE_ONLY_DEFAULT} onStatuses={() => {}} maxJobs={3} onMaxJobs={() => {}}
      preview={preview()} previewError={null} blocked={null} onStart={() => {}} {...props} />,
  );
  const button = /<button[^>]*data-testid="score-only-start"[^>]*>(.*?)<\/button>/.exec(doc);
  if (!button) throw new Error("no Score only button");
  return { doc, button: button[0], label: button[1] };
}

describe("Score only (no scrape)", () => {
  it("defaults to New only and shows the count it will pack before you start", () => {
    const { doc, button, label } = html();
    expect(doc).toMatch(/data-testid="score-only-status-New" checked=""/);
    expect(doc).not.toMatch(/data-testid="score-only-status-Apply" checked=""/);
    expect(doc).toContain("Will pack 3 of 113 New jobs (capped at 3).");
    expect(label).toBe("Score only (no scrape)");
    expect(button).not.toContain(` disabled=""`);
  });

  it("cannot start with nothing to pack, no status, or a live run", () => {
    expect(html({ preview: preview({ to_pack: 0, with_status: 0 }) }).button).toContain(` disabled=""`);
    expect(html({ preview: preview({ to_pack: 0, with_status: 0 }) }).doc).toContain("Nothing to score: no New jobs.");
    expect(html({ statuses: [] }).doc).toContain("Pick at least one status.");
    expect(html({ statuses: [] }).button).toContain(` disabled=""`);
    const live = html({ blocked: "live" });
    expect(live.button).toContain(` disabled=""`);
    expect(live.label).toBe("A run is live");
  });

  it("sends auto-score with only the scorable statuses, in pipeline order", () => {
    expect(scoreOnlyBody(["Watch", "New", "Passed"], 20)).toMatchObject({ mode: "auto-score", statuses: ["New", "Watch"], max_jobs: 20 });
    expect(scoreOnlyBody(["New"], -4).max_jobs).toBe(0);
  });

  it("reads a run's kind and statuses from its options", () => {
    expect(isScoreOnly({ options: { categories: [], statuses: ["New"] } })).toBe(true);
    expect(isScoreOnly({ options: { categories: ["Bank-only"] } })).toBe(false);
    expect(runStatuses({ options: { categories: [] } })).toEqual(["New", "Apply", "Watch"]);
    expect(runStatuses({ options: { statuses: ["New"] } })).toEqual(["New"]);
  });

  it("says when rows are already in a waiting pack", () => {
    expect(previewText(preview({ to_pack: 2, with_status: 3, in_waiting_packs: 1, max_jobs: 0 })))
      .toBe("Will pack 2 of 3 New jobs (1 already in a waiting pack).");
    expect(previewText(preview({ to_pack: 0, with_status: 3, in_waiting_packs: 3, max_jobs: 0 })))
      .toBe("Nothing to score: all 3 New jobs are in a pack still waiting to be scored.");
  });
});
