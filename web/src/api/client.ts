import createClient from "openapi-fetch";
import { getSettings } from "@/lib/settings";
import type { paths } from "./schema";

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export const isApiDown = (e: unknown): boolean => e instanceof ApiError && e.status === 0;

export function apiBase(): string {
  return getSettings().apiBase.replace(/\/+$/, "");
}

const fetchWithBase: typeof fetch = async (input, init) => {
  try {
    return await fetch(input, init);
  } catch (e) {
    throw new ApiError(0, `The API did not answer${e instanceof Error ? `: ${e.message}` : ""}`);
  }
};

export async function sendToBase(req: Request, base: string): Promise<Response> {
  const url = new URL(req.url);
  const body = req.method === "GET" || req.method === "HEAD" ? undefined : await req.arrayBuffer();
  return fetchWithBase(base + url.pathname + url.search, {
    method: req.method,
    headers: req.headers,
    body: body && body.byteLength > 0 ? body : undefined,
    signal: req.signal,
    credentials: req.credentials,
    cache: req.cache,
    redirect: req.redirect,
  });
}

export const client = createClient<paths>({
  baseUrl: "",
  fetch: (req) => {
    const base = apiBase();
    return base ? sendToBase(req, base) : fetchWithBase(req);
  },
  querySerializer: { array: { style: "form", explode: true } },
});

function detailOf(error: unknown): string {
  if (typeof error === "object" && error !== null && "detail" in error) {
    const d = error.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((x: unknown) =>
          typeof x === "object" && x !== null && "msg" in x && typeof x.msg === "string" ? x.msg : "",
        )
        .filter(Boolean)
        .join("; ");
    }
  }
  return "";
}

export function unwrap<T>(r: { data?: T; error?: unknown; response: Response }): T {
  if (r.error !== undefined || r.data === undefined) {
    const msg = detailOf(r.error) || `${r.response.status} ${r.response.statusText}`.trim();
    throw new ApiError(r.response.status, msg);
  }
  return r.data;
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    return e.status === 0 ? `The API is not reachable. Check that api.py is running. (${e.message.replace(/^The API did not answer:? ?/, "") || "no answer"})` : e.message;
  }
  return e instanceof Error ? e.message : String(e);
}

export async function fetchText(path: string): Promise<string> {
  const res = await fetchWithBase(apiBase() + path);
  if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText}`);
  return res.text();
}

export async function downloadCsv(path: string, init?: RequestInit): Promise<Blob> {
  const res = await fetchWithBase(apiBase() + path, init);
  if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText}`);
  return res.blob();
}
