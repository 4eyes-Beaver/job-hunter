
export const readerActions = [
	"ClickStatus",
	"UnlockStatus",
	"PackForScoring",
	"DropScoreCsv",
	"ImportChatWithStatus",
	"ResetScores",
];

const LOCKED = ["Passed", "Applied", "Interview", "Rejected", "Pending Review"];

function base(v) {
	if (v.status === "Absent") return "Not in the register";
	if (v.status === "Applied") {
		if (v.appliedAt === "fresh") return "Applied, under 14 days";
		if (v.lastApply === "recent") return "Applied again, first Applied stamp over 14 days old";
		return "Applied, over 14 days";
	}
	if (v.status === "No Reply after applied" && v.lastApply === "recent")
		return "No Reply after applied, you marked Applied under 14 days ago";
	if (v.status === "No Reply after applied") return v.status;
	if (v.appliedAt === "fresh") return `${v.status}, Applied stamp under 14 days old`;
	if (v.appliedAt === "old") return `${v.status}, Applied stamp over 14 days old`;
	return v.status;
}

export function state(v) {
	let label = base(v);
	const kept =
		v.status === v.decided ||
		(v.decided === "Applied" && v.status === "No Reply after applied");
	if (LOCKED.includes(v.decided) && !kept) label += `, you had marked ${v.decided}`;
	if (v.inPack) label += ", scoring in progress";
	return label;
}

export function group(v) {
	if (["Absent", "New", "Apply"].includes(v.status)) return "Not reviewed";
	if (v.status === "Skip") return "Skipped by JEV or you";
	if (v.status === "Pending Review") return "Waiting for you";
	if (v.status === "Passed") return "Passed";
	if (v.status === "Rejected") return "Closed";
	return "Application live";
}

export const groupColors = {
	"Not reviewed": "#eef2f7",
	"Waiting for you": "#fff4cc",
	"Skipped by JEV or you": "#f1f1f1",
	Passed: "#e8e8e8",
	"Application live": "#dff3e4",
	Closed: "#f3e3f7",
};

function score(s) {
	return s === "zero" ? "score 0" : "score above 0";
}

export function step(action, before, after) {
	switch (action) {
		case "ScrapeInsert":
			return "the scrape finds the listing";
		case "ClickStatus":
			return `you click ${after.status}`;
		case "UnlockStatus":
			return `you unlock and set ${after.status}`;
		case "PackForScoring":
			return "you click Auto-score";
		case "ScorerImport":
			return `the scorer imports ${score(after.csvScore)}`;
		case "DropScoreCsv":
			return `you drop the old score CSV (${score(after.csvScore)})`;
		case "ImportChatWithStatus":
			return `you import Chat scores with apply-status (${after.status})`;
		case "ResetScores":
			return "you run reset-scores";
		case "FourteenDaysPass":
			return "14 days pass";
		case "PromoteNoReply":
			return "you open Analytics";
		default:
			return action;
	}
}

export function cause(v, facts, invariant) {
	if (invariant === "DecisionKept") {
		if (v.status === "New") return "reset-scores moved a No Reply job back to New";
		if (v.status === "Apply" || (v.status === "Skip" && v.csvScore === "none"))
			return "a Chat score import with apply-status overwrote a No Reply job";
		if (v.decided === "Applied") return "an old score CSV dropped on the Score page overwrote a No Reply job";
		if (v.decided === "Passed") return "a score import that started before you passed the job undid your Passed";
		return `${v.status} replaced your ${v.decided}`;
	}
	if (invariant === "ReviewKept") return "a score import moved the job out of Pending Review";
	if (invariant === "NoReplyOnlyAfterWait")
		return "the 14 days count from the first Applied stamp, not from your latest Applied";
	return null;
}
