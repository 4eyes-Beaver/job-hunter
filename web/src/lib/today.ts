import { useSyncExternalStore } from "react";

const KEY = "job-ops.decided.v1";
const today = () => new Date().toLocaleDateString("en-CA");

function read(): number {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(KEY) ?? "null");
    if (typeof raw === "object" && raw !== null && "date" in raw && "n" in raw && raw.date === today() && typeof raw.n === "number") {
      return raw.n;
    }
  } catch {
    return 0;
  }
  return 0;
}

let n = typeof localStorage === "undefined" ? 0 : read();
const subs = new Set<() => void>();

export function addDecided(k: number): void {
  n = Math.max(0, read() + k);
  localStorage.setItem(KEY, JSON.stringify({ date: today(), n }));
  subs.forEach((s) => s());
}

export function useDecidedToday(): number {
  return useSyncExternalStore((s) => { subs.add(s); return () => subs.delete(s); }, () => n, () => n);
}
