import type { Analytics, Facets, Meta, Run, RunCheck, RunEvent } from "@/api/types";
import type { PagePath } from "./nav";
import type { Tone } from "./tone";

export const MAP_W = 1400;
export const MAP_H = 616;
export const NODE_H = 46;
export const NODE_W = 160;
export const COL = 180;
export const MAX_LABEL_CHARS = 14;

export const STAGES = [
  { id: "sources", label: "Sources", note: "boards + cards", y: 44 },
  { id: "scrape", label: "Scrape", note: "parallel", y: 118 },
  { id: "store", label: "Store", note: "jobs.sqlite", y: 192 },
  { id: "score", label: "JEV score", note: "parallel packs", y: 266 },
  { id: "status", label: "Status", note: "JEV decision", y: 340 },
  { id: "triage", label: "Triage", note: "you decide", y: 414 },
  { id: "applied", label: "Applied", note: "follow-up loop", y: 488 },
  { id: "outcome", label: "Outcome", note: "employer", y: 562 },
] as const;
export type StageId = (typeof STAGES)[number]["id"];
export const stageY = (s: StageId): number => STAGES.find((x) => x.id === s)?.y ?? 0;

export type MapData = {
  facets?: Facets;
  meta?: Meta;
  analytics?: Analytics;
  run?: Run;
  events?: readonly RunEvent[];
  checks?: readonly RunCheck[];
};

export type Count = { value: number | string | null; sub: string; missing?: string; dim?: boolean; fail?: boolean };
export type MapLink = { label: string; to: PagePath; search?: Record<string, string> };
export type NodeTone = Tone | "accent";

export type MapNode = {
  id: string;
  stage: StageId;
  x: number;
  w: number;
  label: string;
  short?: string;
  what: string;
  code: string;
  kind: string;
  tone: NodeTone;
  count: (d: MapData) => Count;
  link: (d: MapData) => MapLink;
};

const status = (d: MapData, s: string): number | null => (d.facets ? d.facets.by_status[s] ?? 0 : null);
const toRegister = (search: Record<string, string>): MapLink => ({ label: "Open in Job register", to: "/register", search: { view: "all", ...search } });
const toRuns = (d: MapData): MapLink => ({ label: "Open in Runs", to: "/runs", search: d.run ? { run: d.run.run_id } : {} });
const streams = (d: MapData) => Object.values(d.run?.streams ?? {});
const sumStreams = (d: MapData, key: "found" | "duplicates"): number | null => {
  const s = streams(d);
  if (!d.run) return null;
  const vals = s.map((x) => x[key]).filter((v): v is number => typeof v === "number");
  return s.length && !vals.length ? null : vals.reduce((a, b) => a + b, 0);
};
const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

export function laneCount(d: MapData, i: number): Count {
  const name = d.run?.packs[i];
  if (!d.run) return { value: null, sub: "no run yet", missing: "No run in the runs API yet." };
  if (!name) return { value: 0, sub: "no pack last run", dim: true };
  const ev = d.events?.find((e) => e.step === "score" && e.counts.pack === name);
  const scored = num(ev?.counts.scored);
  const packed = num(ev?.counts.packed);
  if (scored === null) return { value: "–", sub: "not scored yet", dim: true };
  return { value: scored, sub: `${scored} of ${packed ?? "?"} scored`, fail: ev?.level === "error" };
}

const BOARD_WHAT: Record<string, string> = {
  linkedin: "Job board. The scraper reads it for each card query.",
  seek: "Job board. Bank-only queries filter Seek by company, from the banks roster.",
  indeed: "Job board. Bank-only results match the employer name against the banks roster.",
  efinancialcareers: "Job board for finance roles.",
  glassdoor: "Job board that job_hunter keeps off by default (DEFAULT_BOARDS). SCRAPE_BOARDS can turn it on.",
};

function board(id: string, label: string, x: number, short?: string): MapNode {
  return {
    id, stage: "sources", x, w: NODE_W, label, ...(short ? { short } : {}), what: BOARD_WHAT[id] ?? "Job board.", code: "job_scraper.py · BOARDS", kind: "board", tone: "neutral",
    count: (d) => ({ value: d.facets ? d.facets.by_board[id] ?? 0 : null, sub: id === "glassdoor" ? "off by default" : "in register", dim: id === "glassdoor" }),
    link: () => toRegister({ board: id }),
  };
}

function lane(i: number, x: number): MapNode {
  return {
    id: `lane${i + 1}`, stage: "score", x, w: NODE_W, label: `Pack lane ${i + 1}`,
    what: "One pack of the last run. The scorer scores the packs in parallel; each job gets an ad call and a fit call.",
    code: "exports/packs/run_<id>_s<n>_n<jobs>.json", kind: `pack · lane ${i + 1}`, tone: "neutral",
    count: (d) => laneCount(d, i),
    link: () => ({ label: "Open in Scoring & eval", to: "/scoring" }),
  };
}

export const NODES: readonly MapNode[] = [
  { id: "cards", stage: "sources", x: 220, w: NODE_W, label: "Search cards", kind: "config", tone: "neutral",
    what: "Saved searches. Each card is a set of queries and boards.", code: "orchestrator.py · CATEGORIES",
    count: (d) => ({ value: d.meta ? d.meta.run_categories.length : null, sub: d.run ? `${streams(d).length} ran last run` : "cards" }),
    link: () => ({ label: "Open in Runs", to: "/runs", search: { new: "run" } }) },
  board("linkedin", "LinkedIn", 400),
  board("seek", "Seek", 580),
  board("indeed", "Indeed", 760),
  board("efinancialcareers", "eFinancialCareers", 940, "EFCareer"),
  board("glassdoor", "Glassdoor", 1120),
  { id: "roster", stage: "sources", x: 1300, w: NODE_W, label: "Banks roster", kind: "config", tone: "neutral",
    what: "Sydney banks. They feed the Seek company filter, the Indeed employer match and the JEV financial-services prior.",
    code: "database/banks_sydney.json",
    count: () => ({ value: null, sub: "banks_sydney.json", missing: "The API has no field for the banks roster size." }),
    link: () => ({ label: "Open in Settings", to: "/settings" }) },
  { id: "scrape", stage: "scrape", x: 430, w: NODE_W, label: "Scrape", kind: "step · scraping", tone: "neutral",
    what: "Runs each card on each board in parallel, with retries. It writes new jobs to the register.",
    code: "orchestrator.py · step scraping",
    count: (d) => ({ value: sumStreams(d, "found"), sub: "found last run", missing: d.run ? "This run has no found counts (it is older than the field)." : "No run yet." }),
    link: toRuns },
  { id: "dedupe", stage: "scrape", x: 610, w: NODE_W, label: "Dedupe", kind: "step · scraping", tone: "neutral",
    what: "Drops a job that is already in the register. The key is the base URL and the board reference ID.",
    code: "job_db.py · (base_url, ref_id)",
    count: (d) => ({ value: sumStreams(d, "duplicates"), sub: "duplicates skipped", missing: d.run ? "This run has no duplicate counts." : "No run yet." }),
    link: toRuns },
  { id: "register", stage: "scrape", x: 790, w: NODE_W, label: "Register", kind: "database", tone: "neutral",
    what: "The job database. Every job has one status. The status counts on this map come from it.",
    code: "database/jobs.sqlite",
    count: (d) => ({ value: d.facets?.total ?? null, sub: "jobs.sqlite" }),
    link: () => toRegister({}) },
  { id: "new", stage: "store", x: 610, w: NODE_W, label: "New", kind: "status · waits for a pack", tone: "warn",
    what: "Jobs in the register with no JEV score. They wait for the next pack.", code: "status New",
    count: (d) => ({ value: status(d, "New"), sub: "not scored yet" }),
    link: () => toRegister({ status: "New" }) },
  { id: "pack", stage: "store", x: 790, w: NODE_W, label: "Pack", kind: "step · exporting", tone: "neutral",
    what: "Writes New jobs into score packs. The scorer reads packs, not the database.", code: "orchestrator.py · step exporting",
    count: (d) => ({ value: d.run ? d.run.packed_jobs ?? 0 : null, sub: d.run ? `${d.run.packs.length} pack(s) last run` : "no run yet" }),
    link: toRuns },
  { id: "canary", stage: "score", x: 610, w: NODE_W, label: "Golden-jobs canary", short: "Golden canary", kind: "check", tone: "neutral",
    what: "Scores the golden jobs again. A golden job that changes its decision fails the run check.",
    code: "run_health.py · check canary",
    count: (d) => {
      const c = d.checks?.find((x) => x.check === "canary");
      if (!c) return { value: null, sub: "no canary check", missing: "The last run has no canary check row." };
      return { value: c.severity, sub: c.observed ?? c.detail, fail: c.severity === "fail" };
    },
    link: () => ({ label: "Open in JEV history", to: "/history", search: { kind: "canary" } }) },
  lane(0, 790),
  lane(1, 970),
  lane(2, 1150),
  { id: "pending", stage: "status", x: 790, w: NODE_W, label: "Pending Review", kind: "status · decide", tone: "accent",
    what: "Jobs that JEV accepts. They wait for your decision: Apply, Watch, Passed or Skip.", code: "status Pending Review",
    count: (d) => ({ value: status(d, "Pending Review"), sub: "JEV accept · for you" }),
    link: () => ({ label: "Open the work queue", to: "/register", search: { view: "queue" } }) },
  { id: "unknown", stage: "status", x: 970, w: NODE_W, label: "Unknown", kind: "decision", tone: "quiet",
    what: "JEV could not decide. The job stays New and goes into the next pack.", code: "decision unknown",
    count: (d) => ({ value: d.facets ? d.facets.by_decision.unknown ?? 0 : null, sub: "stays New" }),
    link: () => toRegister({ decision: "unknown" }) },
  { id: "skip", stage: "status", x: 1150, w: NODE_W, label: "Skip", kind: "status", tone: "neutral",
    what: "Jobs that JEV rejects, and jobs you skip. They stay out of your queue.", code: "status Skip",
    count: (d) => ({ value: status(d, "Skip"), sub: "JEV reject or you" }),
    link: () => toRegister({ status: "Skip" }) },
  { id: "apply", stage: "triage", x: 430, w: NODE_W, label: "Apply", kind: "status · yours", tone: "ok",
    what: "Jobs you chose to apply for. Send the application, then mark the job Applied.", code: "status Apply",
    count: (d) => ({ value: status(d, "Apply"), sub: "shortlist" }),
    link: () => toRegister({ status: "Apply" }) },
  { id: "watch", stage: "triage", x: 610, w: NODE_W, label: "Watch", kind: "status · yours", tone: "violet",
    what: "Jobs you keep an eye on. They stay on the shortlist.", code: "status Watch",
    count: (d) => ({ value: status(d, "Watch"), sub: "shortlist" }),
    link: () => toRegister({ status: "Watch" }) },
  { id: "passed", stage: "triage", x: 790, w: NODE_W, label: "Passed", kind: "status · yours", tone: "neutral",
    what: "Jobs that JEV accepted and you declined. Only you set Passed.", code: "status Passed",
    count: (d) => ({ value: status(d, "Passed"), sub: "you said no" }),
    link: () => toRegister({ status: "Passed" }) },
  { id: "skipyou", stage: "triage", x: 970, w: NODE_W, label: "Skip (you)", kind: "status · yours", tone: "neutral",
    what: "Accepted jobs that you moved to Skip.", code: "status Skip · writer user",
    count: () => ({ value: null, sub: "you skipped", missing: "The facets API does not split Skip into JEV reject and your skip." }),
    link: () => toRegister({ status: "Skip", decision: "accept" }) },
  { id: "applied", stage: "applied", x: 430, w: NODE_W, label: "Applied", kind: "status", tone: "ok",
    what: "Applications that are out. With no reply after the wait, the job is due a follow-up.", code: "status Applied",
    count: (d) => ({ value: status(d, "Applied"), sub: d.analytics ? `${d.analytics.impact.applied} sent in total` : "sent" }),
    link: () => toRegister({ status: "Applied", sort: "applied_at", order: "asc" }) },
  { id: "follow", stage: "applied", x: 790, w: NODE_W, label: "Follow-up due", kind: "queue · needs you", tone: "warn",
    what: "Applications with no reply after the wait. Log a follow-up, or let the run move the job to No reply.",
    code: "work_queue.follow_up",
    count: (d) => ({ value: d.facets?.work_queue?.follow_up ?? null, sub: d.facets?.work_queue ? `${d.facets.work_queue.follow_up_after_days}+ days, no reply` : "no reply",
      missing: "This API has no work_queue field." }),
    link: () => ({ label: "Open the Dashboard", to: "/" }) },
  { id: "interview", stage: "outcome", x: 430, w: NODE_W, label: "Interview", kind: "status", tone: "gold",
    what: "Applications that got an interview.", code: "status Interview",
    count: (d) => ({ value: status(d, "Interview"), sub: "prepare" }),
    link: () => toRegister({ status: "Interview" }) },
  { id: "rejected", stage: "outcome", x: 610, w: NODE_W, label: "Rejected", kind: "status", tone: "neutral",
    what: "Applications that the employer declined. Only the employer's answer sets Rejected.", code: "status Rejected",
    count: (d) => ({ value: status(d, "Rejected"), sub: "employer said no" }),
    link: () => toRegister({ status: "Rejected" }) },
  { id: "noreply", stage: "outcome", x: 790, w: NODE_W, label: "No reply", kind: "status", tone: "neutral",
    what: "Applications with no answer. A run moves them here after the follow-up window.", code: "status No Reply after applied",
    count: (d) => ({ value: status(d, "No Reply after applied"), sub: "after applied" }),
    link: () => toRegister({ status: "No Reply after applied" }) },
];
export type NodeId = string;

export function nodeLabel(n: Pick<MapNode, "label" | "short">): string {
  const l = n.short ?? n.label;
  return l.length > MAX_LABEL_CHARS ? `${l.slice(0, MAX_LABEL_CHARS - 1)}…` : l;
}
export const nodeById = (id: NodeId): MapNode | undefined => NODES.find((n) => n.id === id);

export type MapEdge = { from: NodeId; to: NodeId; dash?: boolean; off?: boolean; label?: string;
  via?: readonly (readonly [number, number])[]; labelAt?: readonly [number, number] };

export const EDGES: readonly MapEdge[] = [
  { from: "cards", to: "scrape" }, { from: "linkedin", to: "scrape" }, { from: "seek", to: "scrape" }, { from: "indeed", to: "scrape" },
  { from: "efinancialcareers", to: "scrape" }, { from: "glassdoor", to: "scrape", dash: true, off: true },
  { from: "scrape", to: "dedupe" }, { from: "dedupe", to: "register" },
  { from: "register", to: "new" }, { from: "new", to: "pack" },
  { from: "pack", to: "canary", dash: true }, { from: "pack", to: "lane1" }, { from: "pack", to: "lane2" }, { from: "pack", to: "lane3" },
  { from: "roster", to: "lane3", dash: true, label: "fs prior", via: [[1300, 67], [1300, 266], [1230, 266]], labelAt: [1310, 160] },
  { from: "lane1", to: "pending" }, { from: "lane2", to: "pending" }, { from: "lane3", to: "pending" },
  { from: "lane1", to: "skip" }, { from: "lane2", to: "skip" }, { from: "lane3", to: "skip" }, { from: "lane2", to: "unknown", dash: true },
  { from: "pending", to: "apply" }, { from: "pending", to: "watch" }, { from: "pending", to: "passed" }, { from: "pending", to: "skipyou" },
  { from: "apply", to: "applied" }, { from: "applied", to: "follow" },
  { from: "follow", to: "applied", dash: true, label: "follow-up loop", via: [[740, 465], [740, 452], [470, 452], [470, 465]], labelAt: [560, 448] },
  { from: "applied", to: "interview" }, { from: "applied", to: "rejected" }, { from: "follow", to: "noreply", label: "after the wait", labelAt: [798, 528] },
];

export function nodesForEvent(e: Pick<RunEvent, "step" | "message" | "counts" | "level">, run?: Pick<Run, "packs">): NodeId[] {
  const c = e.counts;
  switch (e.step) {
    case "start": return ["cards"];
    case "scrape": {
      if (typeof c.stray === "string" || /another jobs database/.test(e.message)) return ["register"];
      if (Array.isArray(c.cards)) return ["cards", "scrape"];
      if (typeof c.card === "string") return (num(c.duplicates) ?? 0) > 0 ? ["scrape", "dedupe", "register"] : ["scrape", "register"];
      return ["scrape"];
    }
    case "pack": return num(c.packed) !== null ? ["new", "pack"] : ["pack"];
    case "score": case "import": {
      const i = typeof c.pack === "string" && run ? run.packs.indexOf(c.pack) : -1;
      const ln = i >= 0 && i < 3 ? [`lane${i + 1}`] : ["lane1", "lane2", "lane3"];
      if (e.step === "import") return [...ln, "pending", "skip"];
      return typeof c.pack === "string" ? ln : ["pack", ...ln];
    }
    case "status":
      if (num(c.moved) !== null) return ["follow", "noreply"];
      return ["pending", "skip", "new"];
    case "end": return ["register"];
    case "health": return ["canary"];
    default: return [];
  }
}

export const countText = (c: Count): string => (c.value === null ? "-" : typeof c.value === "number" ? c.value.toLocaleString("en-AU") : c.value);

export type MapSearch = { replay: boolean; node: NodeId | null; run: string | null };
export function parseMapSearch(raw: Record<string, unknown>): MapSearch {
  const node = typeof raw.node === "string" && nodeById(raw.node) ? raw.node : null;
  const run = typeof raw.run === "string" && /^[\w-]{1,80}$/.test(raw.run) ? raw.run : null;
  return { replay: raw.replay === "1" || raw.replay === 1 || raw.replay === true, node, run };
}
