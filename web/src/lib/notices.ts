import { useSyncExternalStore } from "react";

export type Notice = {
  id: number;
  tone: "info" | "warn" | "error";
  text: string;
  action?: { label: string; run: () => void };
};

let list: Notice[] = [];
let next = 1;
const subs = new Set<() => void>();
const emit = () => subs.forEach((s) => s());

export function notify(n: Omit<Notice, "id">, ttlMs = 8000): void {
  const id = next++;
  list = [...list.slice(-2), { ...n, id }];
  emit();
  setTimeout(() => dismiss(id), ttlMs);
}

export function dismiss(id: number): void {
  list = list.filter((n) => n.id !== id);
  emit();
}

export function useNotices(): Notice[] {
  return useSyncExternalStore(
    (s) => {
      subs.add(s);
      return () => subs.delete(s);
    },
    () => list,
    () => list,
  );
}
