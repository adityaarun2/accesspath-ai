"use client";

import { useSyncExternalStore } from "react";
import type { Answer, CalendarEvent, Place, Plan, Prefs, Request, Source, Alert } from "./types";

/** With NEXT_PUBLIC_API_URL set the site talks to a server; otherwise the engine runs in a worker. */
const API = process.env.NEXT_PUBLIC_API_URL;
const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const HISTORY =
  process.env.NEXT_PUBLIC_SNAPSHOT_URL ??
  "https://raw.githubusercontent.com/adityaarun2/accesspath-ai/data/snapshot.json";

export type EngineState = {
  phase: "starting" | "ready" | "failed";
  progress: string;
  sources: Source[];
};
let state: EngineState = { phase: "starting", progress: "Loading the checker", sources: [] };
const listeners = new Set<() => void>();
const set = (next: Partial<EngineState>) => {
  state = { ...state, ...next };
  listeners.forEach((f) => f());
};

export class FriendlyError extends Error {}

type Waiting = { resolve: (v: unknown) => void; reject: (e: Error) => void };
let worker: Worker | null = null;
let started: Promise<void> | null = null;
let nextId = 1;
const waiting = new Map<number, Waiting>();

export function start(): Promise<void> {
  if (started) return started;
  started = API ? startRemote() : startWorker();
  started.catch(() => {
    started = null;
    worker?.terminate();
    worker = null;
    set({ phase: "failed" });
  });
  return started;
}

async function startRemote() {
  set({ phase: "ready", sources: await remote("GET", "/sources") });
}

function startWorker() {
  set({ phase: "starting", progress: "Loading the checker" });
  return new Promise<void>((resolve, reject) => {
    worker = new Worker(`${BASE}/engine-worker.js`, { type: "module" });
    worker.onerror = () => reject(new Error("The checker could not start."));
    worker.onmessage = ({ data }) => {
      if (data.type === "progress") set({ progress: data.text });
      if (data.type === "ready") {
        set({ phase: "ready", sources: data.sources });
        resolve();
      }
      if (data.type === "failed") reject(new Error(data.text));
      const w = waiting.get(data.id);
      if (!w) return;
      waiting.delete(data.id);
      if (data.type === "result") w.resolve(data.result);
      else w.reject(data.friendly ? new FriendlyError(data.friendly) : new Error("The check failed."));
    };
    worker.postMessage({ method: "start", payload: { base: BASE, history: HISTORY } });
  });
}

async function remote(method: string, path: string, body?: unknown) {
  const reply = await fetch(API + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await reply.json();
  if (!reply.ok) throw typeof data.detail === "string" ? new FriendlyError(data.detail) : new Error("Request failed");
  return data;
}

async function call<T>(method: string, payload: unknown): Promise<T> {
  await start();
  const id = nextId++;
  return new Promise<T>((resolve, reject) => {
    waiting.set(id, { resolve: resolve as (v: unknown) => void, reject });
    worker!.postMessage({ id, method, payload });
  });
}

export const ask = (text: string, prefs: Prefs, previous: Request | null, demo: boolean) => {
  const body = { text, prefs, previous, use_demo: demo };
  return API ? (remote("POST", "/ask", body) as Promise<Answer>) : call<Answer>("ask", body);
};
export const checkPlans = (plans: Plan[]) =>
  API
    ? (remote("POST", "/check", plans) as Promise<{ plans: Plan[]; alerts: Alert[] }>)
    : call<{ plans: Plan[]; alerts: Alert[] }>("check_plans", { plans });
export const readCalendar = (ics: string) =>
  API
    ? (remote("POST", "/calendar", { ics, consent: true }) as Promise<CalendarEvent[]>)
    : call<CalendarEvent[]>("read_calendar", { ics });

let places: Promise<Place[]> | null = null;
export const getPlaces = () => {
  places ??= (API ? remote("GET", "/places") : call<{ places: Place[] }>("places", {})).then((r) => r.places);
  places.catch(() => (places = null));
  return places;
};

export async function refresh() {
  const sources = API ? await remote("GET", "/sources") : await call<Source[]>("refresh", {});
  set({ sources });
}

export function useEngine(): EngineState {
  return useSyncExternalStore(
    (f) => {
      listeners.add(f);
      return () => listeners.delete(f);
    },
    () => state,
    () => state,
  );
}
