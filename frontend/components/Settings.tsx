"use client";

import { useState } from "react";
import { deleteEverything, update, useSaved } from "@/lib/store";
import type { Prefs } from "@/lib/types";

const WALKS: [string, number | null][] = [
  ["No limit", null],
  ["Up to 500 feet (about 2 minutes)", 150],
  ["Up to 1,000 feet (about 4 minutes)", 300],
  ["Up to 2,000 feet (about 8 minutes)", 600],
];

export function Settings() {
  const { prefs } = useSaved();
  const [message, setMessage] = useState("");
  const [sure, setSure] = useState(false);
  const change = (p: Partial<Prefs>) => {
    update((s) => ({ prefs: { ...s.prefs, ...p } }));
    setMessage("Saved.");
  };
  return (
    <div className="max-w-2xl pt-6">
      <h1 className="font-display text-5xl">Accessibility settings</h1>
      <p className="mt-3 text-muted">These apply to every check. You never need to tell us why.</p>
      <fieldset className="mt-8 space-y-2">
        <legend className="sr-only">What you need</legend>
        {([["step_free", "I need step-free access", "We leave out stairs and flag elevator, ramp and entrance problems."],
          ["avoid_elevators", "Avoid elevators", "We only suggest paths that don’t use one."]] as const).map(([key, title, note]) => (
          <label key={key} className="flex min-h-11 items-start gap-3 py-2">
            <input type="checkbox" checked={prefs[key]} onChange={(e) => change({ [key]: e.target.checked })} className="mt-1 size-5 shrink-0 accent-accent" />
            <span>
              <span className="font-semibold">{title}</span>
              <span className="block text-muted">{note}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <label htmlFor="walk" className="label mt-6">Longest distance on campus</label>
      <select id="walk" className="field max-w-sm" value={prefs.max_walk_m ?? ""} onChange={(e) => change({ max_walk_m: e.target.value ? Number(e.target.value) : null })}>
        {WALKS.map(([t, v]) => (
          <option key={t} value={v ?? ""}>{t}</option>
        ))}
      </select>
      <section className="mt-12">
        <h2 className="font-display text-3xl">Your data</h2>
        <p className="mt-2">Settings, plans and alerts are kept in this browser. We have no copy and there is no account.</p>
        {sure ? (
          <div className="mt-4 flex flex-col gap-3 sm:flex-row">
            <button className="btn bg-stop hover:bg-[#7d2020]" onClick={() => { deleteEverything(); setSure(false); setMessage("Everything was deleted."); }}>Yes, delete everything</button>
            <button className="btn-quiet" onClick={() => setSure(false)}>Keep it</button>
          </div>
        ) : (
          <button className="btn-quiet mt-4" onClick={() => setSure(true)}>Delete my settings and plans</button>
        )}
      </section>
      <p role="status" className="mt-4 font-semibold text-accent-deep">{message}</p>
    </div>
  );
}
