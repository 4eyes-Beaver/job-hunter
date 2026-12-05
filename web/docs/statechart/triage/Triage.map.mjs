const pending = (v) => v.reqs.length + v.resps.length + ("queue" in v ? v.queue.length : 0);

export const readerActions = ["Hotkey", "Undo"];

export function state(v) {
	const n = pending(v);
	const parts = [`Row: ${v.status}`, n === 0 ? "nothing pending" : n === 1 ? "1 change pending" : `${n} changes pending`, `undo ${v.stack.length} deep`];
	if (!v.apiUp) parts.push("API down");
	return parts.join(" · ");
}

export function group(v) {
	if (!v.apiUp) return "API down";
	return pending(v) ? "Change pending" : "Settled";
}
export const groupColors = { Settled: "#d1f2eb", "Change pending": "#fdebd0", "API down": "#f2d7d5" };

const STEPS = {
	ApiGoesDown: "the API goes down",
	RequestFails: "a request fails",
	ResponseArrives: "a response arrives",
	ServerApplies: "the server applies a change",
	Undo: "you press U",
	Send: "the next queued change is sent",
};
export function step(action, before, after) {
	if (action === "Hotkey") {
		const q = "queue" in after ? after.queue[after.queue.length] : after.reqs.find((r) => !before.reqs.some((b) => b.id === r.id));
		return q ? `you press ${q.to === "Watch" ? "W" : "P"}` : "you press W or P";
	}
	if (action === "ServerApplies") {
		const q = before.reqs.find((r) => !after.reqs.some((a) => a.id === r.id));
		if (q) return q.kind === "undo" ? `the server applies an undo to ${q.to}` : `the server moves the row to ${q.to}`;
	}
	if (action === "ResponseArrives") {
		const p = before.resps.find((r) => !after.resps.some((a) => a.id === r.id));
		if (p) return p.kind === "undo" ? "the undo's response arrives" : `the response for ${p.id === 0 ? "the first" : "the second"} change arrives`;
	}
	return STEPS[action] ?? action;
}

export function cause(v, facts, invariant) {
	if (invariant === "UndoAllRestores") return "every change was undone, but the row is not back where it started";
	if (invariant === "FailedUndoKept") return "an undo failed and its change left the undo stack";
	return null;
}
