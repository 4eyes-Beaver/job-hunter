export const readerActions = ["Play", "Pause", "Stop", "StepNext", "StepBack"];

export function state(v) {
	if (v.mode === "idle") return v.size === 0 ? "Replay off · no calls" : "Replay off";
	const where = v.index < v.size ? `call ${v.index + 1} of ${v.size}` : `call ${v.index + 1} of ${v.size} (not in the batch)`;
	const parts = [`${v.mode === "playing" ? "Playing" : "Paused"} · ${where}`];
	if (v.mode === "paused" && v.held !== v.index) parts.push(`moved off call ${v.held + 1}`);
	return parts.join(" · ");
}

export function group(v) {
	return v.mode === "idle" ? "Off" : v.mode === "playing" ? "Playing" : "Paused";
}
export const groupColors = { Off: "#e5e8e8", Playing: "#d6eaf8", Paused: "#fdebd0" };

const STEPS = {
	Play: "you press Replay",
	Pause: "you press Pause",
	Stop: "you press Stop",
	Tick: "the replay timer fires",
	StepNext: "you press Next call",
	StepBack: "you press Previous call",
	Refetch: "the batch changes (refetch or filter)",
};
export function step(action, before, after) {
	if (action === "Refetch") return `the batch changes to ${after.size} calls`;
	return STEPS[action] ?? action;
}

export function timer(action) {
	return action === "Tick" ? 2.4 : undefined;
}

export function cause(v, facts, invariant) {
	if (invariant === "IndexInRange") return "the batch shrank and the index was not pulled back";
	if (invariant === "PausedStays") return "a tick queued before Pause still moved the call";
	return null;
}
