import { useCallback, useEffect, useRef, useState } from "react";
import { rescale } from "@/domain/replay";

export type ClockMode = "idle" | "playing" | "paused" | "done";

export function useReplayClock(length: number) {
  const [at, setAt] = useState(0);
  const [mode, setMode] = useState<ClockMode>("idle");
  const raf = useRef(0);
  const base = useRef({ a: 0, t: 0 });
  const lenRef = useRef(length);
  useEffect(() => { lenRef.current = length; }, [length]);

  const tick = useCallback(function tick() {
    const end = lenRef.current;
    const next = Math.min(end, base.current.a + performance.now() - base.current.t);
    setAt(next);
    if (next >= end) {
      raf.current = 0;
      setMode("done");
      return;
    }
    raf.current = requestAnimationFrame(tick);
  }, []);
  const halt = useCallback(() => {
    if (raf.current) cancelAnimationFrame(raf.current);
    raf.current = 0;
  }, []);
  useEffect(() => halt, [halt]);

  const play = useCallback((from: number) => {
    halt();
    const end = lenRef.current;
    const a0 = from >= end ? 0 : Math.max(0, from);
    base.current = { a: a0, t: performance.now() };
    setAt(a0);
    setMode("playing");
    raf.current = requestAnimationFrame(tick);
  }, [halt, tick]);
  const pause = useCallback(() => { halt(); setMode("paused"); }, [halt]);
  const seek = useCallback((a: number) => {
    halt();
    const end = lenRef.current;
    const v = Math.max(0, Math.min(end, a));
    setAt(v);
    setMode(v >= end ? "done" : "paused");
  }, [halt]);
  const reset = useCallback(() => { halt(); setAt(0); setMode("idle"); }, [halt]);
  const changeLength = useCallback((next: number) => {
    const a = rescale(at, lenRef.current, next);
    lenRef.current = next;
    base.current = { a, t: performance.now() };
    setAt(a);
  }, [at]);

  return { at, mode, play, pause, seek, reset, changeLength };
}
