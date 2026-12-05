const name = { p: "the Passed row", n: "the New row" };
const barSays = (v) =>
	Object.keys(v.sel).filter((x) => v.sel[x] !== "none")
		.filter((x) => !v.unlockOn && (v.countsFrom === "grid" ? v.seen[x] : v.sel[x]) === "Passed").length;

export const readerActions = ["ToggleUnlock", "Select", "Hotkey", "BulkApply"];

export function state(v) {
	const parts = [`Passed row: ${v.status.p}, New row: ${v.status.n}`];
	const n = v.reqs.length + v.resps.length;
	if (n) parts.push(n === 1 ? "1 change pending" : `${n} changes pending`);
	const ticked = Object.entries(v.sel).filter(([, s]) => s !== "none").map(([x]) => x);
	if (ticked.length) parts.push(`${ticked.map((x) => (x === "p" ? "Passed row" : "New row")).join(" and ")} ticked, bar says ${barSays(v)} kept`);
	if (v.unlockOn) parts.push("Unlock on");
	return parts.join(" · ");
}

export function group(v) {
	return v.reqs.length + v.resps.length ? "Change pending" : "Settled";
}
export const groupColors = { Settled: "#d1f2eb", "Change pending": "#fdebd0" };

export function step(action, before, after) {
	if (action === "ToggleUnlock") return after.unlockOn ? "you turn Unlock on" : "you turn Unlock off";
	if (action === "Select") {
		const x = Object.keys(after.sel).find((k) => after.sel[k] !== before.sel[k]);
		return after.sel[x] === "none" ? `you untick ${name[x]}` : `you tick ${name[x]}`;
	}
	if (action === "Hotkey") {
		const q = after.reqs.find((r) => !before.reqs.some((b) => b.id === r.id));
		return `you press ${q.to === "Watch" ? "W" : "P"} on the New row`;
	}
	if (action === "BulkApply") return "you click Watch in the bulk bar";
	if (action === "ServerApplies") return "the server applies the change";
	if (action === "ResponseArrives") return "the response arrives and the grid refetches";
	return action;
}

export function cause(v, facts, invariant) {
	if (invariant === "BulkCountTrue") return "the bulk bar counts locks from a row as it was when you ticked it";
	if (invariant === "LocksHold") return "a protected row moved without Unlock";
	if (invariant === "UnlockOneShot") return "Unlock stays on after a change, so the next change is unlocked too";
	return null;
}
