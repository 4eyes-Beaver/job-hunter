const RUN = { idle: "no run", scraping: "Scraping", exporting: "Packing", scoring: "Scoring", done: "Done", failed: "Failed" };
const UI = { none: "nothing", running: "Running", failed: "Run failed", passed: "Passed" };
const PACK = { none: "no pack", waiting: "pack waiting", archived: "pack archived" };
const LOCKED = new Set(["Passed", "Pending Review"]);

export const readerActions = ["ClickRunAll", "ClickScoreOnly", "ClickResume", "ToggleUnlock", "Click", "ClickUndo"];

export function state(v) {
	const kind = v.scoreOnly && v.run !== "idle" ? "Score-only run" : "Run";
	const why = v.run === "failed" && v.interrupted ? " (interrupted)" : "";
	const parts = [`${kind} ${RUN[v.run]}${why}${v.run === "done" ? ` (health ${v.health})` : ""}`, `Runs page shows ${UI[v.uiRun]}`];
	if (v.owner === "gone") {
		parts.push("its process is gone");
		if (!v.apiUp) parts.push("API down");
		if (v.lockBroken) parts.push("a lock changed without Unlock");
		return parts.join(" · ");
	}
	parts.push(`row ${v.status}${LOCKED.has(v.status) ? " 🔒" : ""}`);
	if (v.pack !== "none") parts.push(PACK[v.pack] + (v.pack === "waiting" && v.job === "err" ? ", a JEV call failed" : ""));
	if (!v.apiUp) parts.push("API down");
	if (v.lockBroken) parts.push("a lock changed without Unlock");
	return parts.join(" · ");
}

export function group(v) {
	if (!v.apiUp) return "API down";
	if (v.owner === "gone") return "Process gone";
	if (v.run === "failed") return "Run failed";
	if (v.run === "done") return "Run done";
	if (v.run === "idle") return "No run";
	return "Run live";
}
export const groupColors = { "No run": "#eeeeee", "Run live": "#d6eaf8", "Run done": "#d1f2eb", "Run failed": "#fdebd0", "API down": "#f2d7d5", "Process gone": "#e8daef" };

const STEPS = {
	ClickRunAll: "you click Run all",
	ClickScoreOnly: "you click Score only (no scrape), New picked",
	ClickResume: "you press Resume run",
	ProcessStops: "the run's process stops (Ctrl+C, a reload, a crash)",
	Reap: "the API sees the process is gone and marks the run failed (interrupted)",
	ToggleUnlock: "you toggle Unlock",
	ClickUndo: "you press Undo",
	ApiAnswers: "the API applies the status request",
	RequestFails: "the status request fails (API down)",
	ApiStops: "the API stops",
	ApiStarts: "the API starts again",
	UiPolls: "the Runs page polls",
	Scrape: "the scrape adds the row as New",
	Export: "the run packs the row",
	NoPack: "nothing to score, the run ends",
	NoKey: "the scorer finds no key, the step fails",
	JevAnswers: "JEV answers for the job",
	JevFails: "every JEV attempt fails",
	Archive: "the scorer archives the pack",
	ScoreEnds: "the scoring step ends",
};
export function step(action, before, after) {
	if (action === "Click") return `you mark the row ${after.req.to}${after.req.unlock ? " with Unlock on" : ""}`;
	if (action === "ImportWrites") return `the scorer imports the score (sets ${after.status === before.status && !["New", "Apply", "Watch"].includes(before.status) ? "nothing, row kept" : after.status})`;
	if (action === "ApiAnswers" && after.status === before.status && before.req.to !== before.status)
		return before.req.undo ? "the API refuses your Undo (the row changed since)" : "the API keeps the locked row";
	if (action === "ApiAnswers" && before.req.undo)
		return before.req.unlock ? `the API applies your Undo with Unlock all (sets ${before.req.to})` : `the API applies your Undo, the row is unchanged since (sets ${before.req.to})`;
	if (action === "ApiAnswers") return `the API sets the row ${before.req.to}`;
	if (action === "Export") return after.pack === "waiting" ? `the run packs the ${before.status} row` : `the run packs nothing (the row is ${before.status})`;
	if (action === "ScoreEnds") return after.run === "failed" ? "the scoring step fails (pack left)" : "the scoring step passes";
	return STEPS[action] ?? action;
}

export function cause(v, facts, invariant) {
	if (invariant !== "LockNeedsUnlock") return null;
	return v.writer === "scorer" ? "the scorer import forces its status over the lock" : "Undo sends Unlock all over a lock set after your move";
}
