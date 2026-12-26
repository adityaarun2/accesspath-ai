"use client";

import { useEffect, useRef, useState } from "react";
import { FriendlyError, getPlaces, readCalendar, useEngine } from "@/lib/engine";
import { recheck, update, useSaved } from "@/lib/store";
import { when } from "@/lib/time";
import type { CalendarEvent, Place } from "@/lib/types";
import { PlanForm } from "./PlanForm";

export function Plans() {
  const { plans, alerts, read, prefs } = useSaved();
  const engine = useEngine();
  const [places, setPlaces] = useState<Place[]>([]);
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState("");
  const [consent, setConsent] = useState(false);
  const [events, setEvents] = useState<CalendarEvent[] | null>(null);
  const [error, setError] = useState("");
  const [fresh] = useState(() => new Set<string>());
  const title = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    getPlaces().then(setPlaces, () => undefined);
  }, []);
  useEffect(() => {
    // Mark alerts read once shown, but keep the "New" label for this visit.
    const unseen = alerts.filter((a) => !read.includes(a.id));
    if (!unseen.length) return;
    unseen.forEach((a) => fresh.add(a.id));
    update((s) => ({ read: s.alerts.map((a) => a.id) }));
  }, [alerts, read, fresh]);

  const name = (id: string) => places.find((p) => p.id === id)?.name ?? "";

  async function upload(file: File) {
    setError("");
    setEvents(null);
    try {
      setEvents(await readCalendar(await file.text()));
    } catch (e) {
      setError(e instanceof FriendlyError ? e.message : "We couldn’t read that file.");
    }
  }
  function add(list: CalendarEvent[]) {
    update((s) => ({
      plans: [...s.plans, ...list.map((e) => ({ id: crypto.randomUUID(), label: e.title.slice(0, 80), place: e.place!, start: e.start, minutes: e.minutes, weekly: e.weekly, until: e.until, prefs, paused: false, seen: [] }))],
    }));
    setEvents(null);
    setMessage(`Added ${list.length} ${list.length === 1 ? "plan" : "plans"}.`);
    recheck().catch(() => undefined);
  }

  const usable = events?.filter((e) => e.place) ?? [];
  return (
    <div className="max-w-3xl pt-6">
      <h1 ref={title} tabIndex={-1} className="font-display text-5xl outline-none">My plans</h1>
      <p className="mt-3 text-muted">
        We re-check these when you open this site, and every ten minutes while it stays open. We can’t alert you when it’s closed.
      </p>
      <p role="status" className="mt-2 font-semibold text-accent-deep">{message}</p>
      {engine.phase === "failed" && <p role="alert" className="mt-3 font-semibold text-stop">The checker didn’t load, so these plans have not been checked. Reload the page to try again.</p>}

      {alerts.length > 0 && (
        <section className="mt-8">
          <h2 className="font-display text-3xl">Alerts</h2>
          <ul className="mt-3 divide-y divide-line border-y border-line">
            {alerts.map((a) => (
              <li key={a.id} className="py-4">
                <p className="font-bold">
                  {fresh.has(a.id) && <span className="mr-2 rounded bg-stop px-1.5 py-0.5 text-sm text-white">New</span>}
                  {a.title}
                </p>
                <p>{a.detail}</p>
                <p className="text-sm text-muted">
                  Found {when(a.created)}.{" "}
                  {a.url && (
                    <a className="underline" href={a.url} target="_blank" rel="noreferrer">
                      Official source<span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  )}
                </p>
              </li>
            ))}
          </ul>
          <button className="link mt-2 min-h-11" onClick={() => { update(() => ({ alerts: [] })); setMessage("Alerts cleared."); title.current?.focus(); }}>
            Clear alerts
          </button>
        </section>
      )}

      <section className="mt-8">
        <h2 className="font-display text-3xl">Saved plans</h2>
        {plans.length === 0 && <p className="mt-2">Nothing saved yet. Add a class or visit and we’ll watch for elevator outages and closures that affect it.</p>}
        {plans.length > 0 && (
          <ul className="mt-3 divide-y divide-line border-y border-line">
            {plans.map((p) => (
              <li key={p.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 py-4">
                <div>
                  <p className="font-bold">{p.label}{p.paused && <span className="font-normal text-muted"> (paused)</span>}</p>
                  <p className="text-muted">
                    {[name(p.place), `${p.weekly ? "Weekly from " : ""}${when(p.start)}`].filter(Boolean).join(", ")}
                  </p>
                </div>
                <div className="flex gap-5">
                  <button className="link min-h-11" onClick={() => { update((s) => ({ plans: s.plans.map((x) => (x.id === p.id ? { ...x, paused: !x.paused } : x)) })); setMessage(`${p.label} ${p.paused ? "resumed" : "paused"}.`); }}>
                    {p.paused ? "Resume" : "Pause"}<span className="sr-only"> {p.label}</span>
                  </button>
                  <button className="link min-h-11" onClick={() => { update((s) => ({ plans: s.plans.filter((x) => x.id !== p.id), alerts: s.alerts.filter((x) => x.plan_id !== p.id) })); setMessage(`${p.label} deleted.`); title.current?.focus(); }}>
                    Delete<span className="sr-only"> {p.label}</span>
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
        {adding ? (
          <PlanForm onDone={(ok) => { setAdding(false); setMessage(ok ? "Plan saved." : ""); }} />
        ) : (
          <button className="btn mt-5" onClick={() => { setAdding(true); setMessage(""); }}>Add a plan</button>
        )}
      </section>

      <section className="mt-12">
        <h2 className="font-display text-3xl">Import a calendar</h2>
        <p className="mt-2">Choose an .ics file from Google Calendar, Apple Calendar or Outlook. We read event titles, places and times on this device. Notes and guest lists are ignored.</p>
        <label className="mt-3 flex min-h-11 items-center gap-3">
          <input type="checkbox" className="size-5 shrink-0 accent-accent" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
          Yes, read my calendar file on this device
        </label>
        <label className="label mt-3" htmlFor="ics">Calendar file</label>
        <input id="ics" type="file" accept=".ics,text/calendar" disabled={!consent} className="field max-w-md py-2.5 disabled:bg-paper disabled:text-muted" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload(f); }} />
        {error && <p role="alert" className="mt-3 font-semibold text-stop">{error}</p>}
        <div role="status">
          {events && (
            <div className="mt-4">
              <p>
                Found {events.length} upcoming {events.length === 1 ? "event" : "events"}, {usable.length} at places we cover.
              </p>
              <ul className="mt-2 list-disc pl-5">
                {usable.slice(0, 20).map((e, i) => (
                  <li key={i}>{e.title}, {name(e.place!)}, {when(e.start)}{e.weekly && ", weekly"}</li>
                ))}
              </ul>
              {usable.length > 0 && <button className="btn mt-4" onClick={() => add(usable)}>Monitor {usable.length === 1 ? "this event" : `these ${usable.length} events`}</button>}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
