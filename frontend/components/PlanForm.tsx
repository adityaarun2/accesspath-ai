"use client";

import { useEffect, useRef, useState } from "react";
import { getPlaces } from "@/lib/engine";
import { recheck, update, useSaved } from "@/lib/store";
import { fromNy, nyParts } from "@/lib/time";
import type { Place, Request } from "@/lib/types";

type Props = { request?: Request; onDone: (saved: boolean) => void };

export function PlanForm({ request, onDone }: Props) {
  const { prefs } = useSaved();
  const [places, setPlaces] = useState<Place[]>([]);
  const [error, setError] = useState<{ field: "place" | "date"; text: string } | null>(null);
  const first = useRef<HTMLInputElement>(null);
  const known = request?.window ? nyParts(request.window.start) : null;
  const label = request ? request.label[0].toUpperCase() + request.label.slice(1) : "";

  useEffect(() => {
    getPlaces().then(setPlaces, () => undefined);
    first.current?.focus();
  }, []);

  function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const typed = String(form.get("place")).trim().toLowerCase();
    const place = places.find((p) => p.name.toLowerCase() === typed);
    if (!place) return setError({ field: "place", text: "Choose a building or station from the list." });
    if (!form.get("date") || !form.get("time")) return setError({ field: "date", text: "Add a date and a time." });
    const start = fromNy(String(form.get("date")), String(form.get("time")));
    const weekly = form.get("weekly") === "on";
    if (!weekly && new Date(start).getTime() < Date.now()) return setError({ field: "date", text: "That time has passed. Choose a later one." });
    update((s) => ({
      plans: [...s.plans, { id: crypto.randomUUID(), label: String(form.get("label")).trim() || "Visit", place: place.id, start, minutes: 60, weekly, until: null, prefs, paused: false, seen: [] }],
    }));
    recheck().catch(() => undefined);
    onDone(true);
  }

  const placeName = places.find((p) => p.id === request?.places[0])?.name ?? "";
  return (
    <form onSubmit={save} noValidate className="mt-6 max-w-2xl rounded-xl border border-line bg-white p-5 sm:p-6">
      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="p-label">What is it?</label>
          <input ref={first} id="p-label" name="label" maxLength={80} defaultValue={label} placeholder="Linear algebra" className="field" />
        </div>
        <div>
          <label className="label" htmlFor="p-place">Building or station</label>
          <input id="p-place" name="place" list="places" key={placeName} defaultValue={placeName} autoComplete="off" className="field" aria-invalid={error?.field === "place"} aria-describedby={error?.field === "place" ? "p-error" : undefined} />
          <datalist id="places">
            {places.map((p) => (
              <option key={p.id} value={p.name} />
            ))}
          </datalist>
        </div>
        <div>
          <label className="label" htmlFor="p-date">Date</label>
          <input id="p-date" name="date" type="date" defaultValue={known?.date} className="field" aria-invalid={error?.field === "date"} aria-describedby={error?.field === "date" ? "p-error" : undefined} />
        </div>
        <div>
          <label className="label" htmlFor="p-time">Time (New York)</label>
          <input id="p-time" name="time" type="time" defaultValue={request?.window?.assumed ? "" : known?.time} className="field" aria-invalid={error?.field === "date"} aria-describedby={error?.field === "date" ? "p-error" : undefined} />
        </div>
      </div>
      <label className="mt-4 flex min-h-11 items-center gap-3">
        <input type="checkbox" name="weekly" defaultChecked={request?.recurrence === "weekly"} className="size-5 accent-accent" />
        Repeats every week
      </label>
      {error && (
        <p id="p-error" role="alert" className="mt-2 font-semibold text-stop">
          {error.text}
        </p>
      )}
      <div className="mt-4 flex flex-col gap-3 sm:flex-row">
        <button className="btn">Save plan</button>
        <button type="button" className="btn-quiet" onClick={() => onDone(false)}>
          Cancel
        </button>
      </div>
      <p className="mt-4 text-sm text-muted">Saved on this device only. Nothing is sent to us.</p>
    </form>
  );
}
