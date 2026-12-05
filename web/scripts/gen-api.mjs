import { execFileSync } from "node:child_process";

const base = process.env.JOB_API_URL ?? "http://127.0.0.1:8000";
execFileSync(
  "npx",
  ["openapi-typescript", `${base}/openapi.json`, "-o", "src/api/schema.d.ts"],
  { stdio: "inherit" },
);
