const word = { none: "no run", scraping: "Scraping", packing: "Packing", scoring: "Scoring", failed: "Failed", done: "Done" };
const live = (s) => s === "scraping" || s === "packing" || s === "scoring";

export const readerActions = ["ClickRunAll", "ClickScoreOnly", "ClickResume"];

export function state(v) {
	const shown = v.liveSeen !== "none" ? v.liveSeen : v.listTop;
	const pulses = v.liveSeen !== "none" && !("pillHonest" in v && v.liveErr);
	const parts = [`Panel: ${word[shown]}`];
	if (pulses) parts.push("pill pulses");
	if (v.posting) parts.push(v.scoreOnly ? "Starting… (score only)" : "Starting…");
	if (v.resuming) parts.push("Resuming…");
	if (v.liveErr) parts.push("screen says API not reachable");
	if (!v.apiUp && !v.liveErr) parts.push("API down, not noticed yet");
	if (live(v.server) && !live(shown)) parts.push(`server: ${word[v.server]}`);
	if (!live(v.server) && live(shown)) parts.push(`server: ${word[v.server]}`);
	if (live(v.server) && !v.alive) parts.push("its process is gone");
	if (v.doubled) parts.push("second start refused (409)");
	return parts.join(" · ");
}

export function group(v) {
	if (!v.apiUp || v.liveErr) return "API down";
	if (live(v.server) && !v.alive) return "Process gone";
	if (live(v.server)) return "Run live";
	return "Idle";
}
export const groupColors = { Idle: "#d1f2eb", "Run live": "#d6eaf8", "API down": "#f2d7d5", "Process gone": "#e8daef" };

const STEPS = {
	ClickRunAll: "you click Run all",
	ClickScoreOnly: "you click Score only (no scrape)",
	ProcessDies: "the run's process stops (Ctrl+C, a reload, a crash)",
	StartLands: "the start request returns",
	StartFails: "the start request fails",
	ClickResume: "you click Resume run",
	ResumeLands: "the resume request returns",
	ResumeFails: "the resume request fails",
	RunAdvances: "the run moves to its next step",
	ScoringSucceeds: "scoring finishes",
	LivePoll: "the live poll returns",
	ListPoll: "the run list refetches",
	ApiGoesDown: "the API goes down",
	ApiComesBack: "the API comes back",
};
export function step(action, before, after) {
	if (action === "RunAdvances" && after.server === "failed") return "scoring fails (no scorer key)";
	if (action === "LivePoll" && !after.apiUp) return "the live poll fails";
	if (action === "StartLands" && before.scoreOnly && after.server === "packing" && before.server !== "packing") return "the start returns; the run skips the scrape";
	if ((action === "LivePoll" || action === "ListPoll") && live(before.server) && after.server === "failed")
		return `${action === "LivePoll" ? "the live poll" : "the run list"} returns; the API marks the run failed (interrupted)`;
	return STEPS[action] ?? action;
}

export function timer(action, before) {
	if (action === "LivePoll") return before.liveSeen !== "none" ? 2 : 15;
	return undefined;
}

export function cause(v, facts, invariant) {
	if (invariant === "NoStartWhileLive") return "Run all came back on after the start returned and before the live poll saw the run";
	if (invariant === "NoPulseWhenDown") return "the pill keeps the last live data and pulses after the poll fails";
	if (invariant === "PanelNotStale") return live(v.server) && !v.alive ? "the live poll hides a run whose process is gone, and the list keeps it live" : "the live poll and the run list refetch at different times";
	if (invariant === "NoGhostRun") return "nothing marks a run failed when its process stops; the list keeps it live";
	return null;
}
