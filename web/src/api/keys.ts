import type { JobKey } from "./types";

declare const brand: unique symbol;
export type JobId = string & { readonly [brand]: "JobId" };

const SEP = "\u001f";

export function jobId(key: JobKey): JobId {
  const id = `${key.base_url}${SEP}${key.ref_id}`;
  return brandId(id);
}

export function keyOf(id: JobId): JobKey {
  const i = id.indexOf(SEP);
  return { base_url: id.slice(0, i), ref_id: id.slice(i + 1) };
}

export function parseJobId(raw: unknown): JobId | null {
  if (typeof raw !== "string") return null;
  const i = raw.indexOf(SEP);
  if (i <= 0 || i === raw.length - 1) return null;
  return brandId(raw);
}

function brandId(s: string): JobId {
  // eslint-disable-next-line @typescript-eslint/consistent-type-assertions
  return s as JobId;
}
