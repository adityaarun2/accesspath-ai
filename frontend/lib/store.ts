"use client";

import { useSyncExternalStore } from "react";
import { checkPlans, refresh, start } from "./engine";
import type { Alert, Plan, Prefs } from "./types";

/** Everything the visitor saves stays in this browser's storage. */
type Saved = { prefs: Prefs; plans: Plan[]; alerts: Alert[]; read: string[] };
const KEY = "accesspath";
const EMPTY: Saved = {
  prefs: { step_free: true, avoid_elevators: false, max_walk_m: null },
  plans: [],
  alerts: [],
  read: [],
};
let cache: Saved | null = null;
const listeners = new Set<() => void>();

function load(): Saved {
  if (cache) return cache;
  try {
    cache = { ...EMPTY, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
  } catch {
    cache = EMPTY;
  }
  return cache!;
}

export function update(change: (s: Saved) => Partial<Saved>) {
  cache = { ...load(), ...change(load()) };
  try {
    localStorage.setItem(KEY, JSON.stringify(cache));
  } catch {
    /* private browsing: keep working for this visit */
  }
  listeners.forEach((f) => f());
}

export function deleteEverything() {
  localStorage.removeItem(KEY);
  cache = null;
  listeners.forEach((f) => f());
}

export function useSaved(): Saved {
  return useSyncExternalStore(
    (f) => {
      const other = (e: StorageEvent) => {
        if (e.key === KEY) {
          cache = null;
          f();
        }
      };
      listeners.add(f);
      window.addEventListener("storage", other);
      return () => {
        listeners.delete(f);
        window.removeEventListener("storage", other);
      };
    },
    load,
    () => EMPTY,
  );
}

export async function recheck() {
  const { plans } = load();
  if (!plans.length) return;
  const result = await checkPlans(plans);
  update((s) => ({
    plans: s.plans.map((p) => {
      const checked = result.plans.find((x) => x.id === p.id);
      return checked ? { ...p, seen: checked.seen } : p;
    }),
    alerts: [...result.alerts.filter((a) => !s.alerts.some((b) => b.id === a.id)), ...s.alerts].slice(0, 100),
  }));
}

/** Re-read sources and re-check plans every ten minutes while the site is open and visible. */
export function monitor() {
  let last = Date.now();
  start().then(recheck, () => undefined);
  const tick = async () => {
    if (document.visibilityState !== "visible" || Date.now() - last < 10 * 60_000) return;
    last = Date.now();
    try {
      await refresh();
      await recheck();
    } catch {
      /* the next tick tries again; source status shows what is out of date */
    }
  };
  const timer = setInterval(tick, 60_000);
  document.addEventListener("visibilitychange", tick);
  return () => {
    clearInterval(timer);
    document.removeEventListener("visibilitychange", tick);
  };
}
