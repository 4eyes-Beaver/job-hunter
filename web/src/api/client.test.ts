import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, errorText, sendToBase } from "./client";

const sent: { url: string; init?: RequestInit }[] = [];

beforeEach(() => {
  sent.length = 0;
  vi.stubGlobal("fetch", async (url: string | Request, init?: RequestInit) => {
    sent.push({ url: String(url), init });
    return new Response(JSON.stringify({ run_id: "r1", log: "logs/x.log" }), { status: 202, headers: { "content-type": "application/json" } });
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
});

describe("sendToBase", () => {
  const post = (path: string, body?: unknown) =>
    new Request(`http://localhost${path}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });

  it("sends the JSON body as bytes, not as a stream, and builds one slash", async () => {
    const res = await sendToBase(post("/api/runs", { mode: "auto-score", max_jobs: 3 }), "http://127.0.0.1:8099");
    expect(res.status).toBe(202);
    expect(sent[0]?.url).toBe("http://127.0.0.1:8099/api/runs");
    const { body, method, headers } = sent[0]?.init ?? {};
    expect(method).toBe("POST");
    if (!(body instanceof ArrayBuffer)) throw new Error("The body must be an ArrayBuffer, not a stream.");
    expect(JSON.parse(new TextDecoder().decode(body))).toEqual({ mode: "auto-score", max_jobs: 3 });
    expect(new Headers(headers).get("content-type")).toContain("application/json");
  });

  it("sends a POST without a body (resume) with no body", async () => {
    await sendToBase(post("/api/runs/r1/resume"), "http://127.0.0.1:8099");
    expect(sent[0]?.url).toBe("http://127.0.0.1:8099/api/runs/r1/resume");
    expect(sent[0]?.init?.body).toBeUndefined();
  });

  it("keeps the query string on a GET", async () => {
    await sendToBase(new Request("http://localhost/api/runs?limit=20"), "http://127.0.0.1:8099");
    expect(sent[0]?.url).toBe("http://127.0.0.1:8099/api/runs?limit=20");
    expect(sent[0]?.init?.body).toBeUndefined();
  });
});

describe("errorText", () => {
  it("names the browser's reason when the API did not answer", () => {
    const text = errorText(new ApiError(0, "The API did not answer: Failed to fetch"));
    expect(text).toContain("not reachable");
    expect(text).toContain("Failed to fetch");
  });
});
