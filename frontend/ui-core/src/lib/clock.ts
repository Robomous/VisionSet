import { useSyncExternalStore } from "react";

import { formatWhen } from "./format.js";

const TICK_MS = 60_000;
const listeners = new Set<() => void>();
let now = Date.now();
let timer: ReturnType<typeof setInterval> | undefined;

function tick(): void {
  now = Date.now();
  for (const listener of listeners) listener();
}

function stop(): void {
  clearInterval(timer);
  timer = undefined;
}

function start(): void {
  stop();
  if (document.visibilityState !== "hidden") timer = setInterval(tick, TICK_MS);
}

function onVisibility(): void {
  if (document.visibilityState !== "hidden") tick();
  start();
}

function subscribe(listener: () => void): () => void {
  if (listeners.size === 0) {
    now = Date.now();
    document.addEventListener("visibilitychange", onVisibility);
    start();
  }
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
    if (listeners.size > 0) return;
    document.removeEventListener("visibilitychange", onVisibility);
    stop();
  };
}

function snapshot(): number {
  // Nothing ticks while nobody listens, so the first reader after a gap catches up.
  if (listeners.size === 0 && Date.now() - now >= TICK_MS) now = Date.now();
  return now;
}

/** `formatWhen`, kept current by one shared minute clock. */
export function useWhen(iso: string): string {
  const ticked = useSyncExternalStore(subscribe, snapshot, snapshot);
  const at = Date.parse(iso);
  // A moment newer than the last tick is recent, not in the future.
  return formatWhen(iso, at > ticked ? Math.min(at, Date.now()) : ticked);
}

export function When({ iso }: { readonly iso: string }): string {
  return useWhen(iso);
}
