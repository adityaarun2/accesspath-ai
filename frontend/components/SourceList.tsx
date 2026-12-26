"use client";

import { useEngine } from "@/lib/engine";
import { ago } from "@/lib/time";

const STATE = { ok: "Up to date", stale: "Out of date", failed: "Could not be read", not_connected: "Not connected" };

export function SourceList() {
  const { sources, phase, progress } = useEngine();
  if (!sources.length) return <p role="status" className="mt-3 text-muted">{phase === "failed" ? "The checker could not load. Reload the page to try again." : `${progress}…`}</p>;
  return (
    <ul className="mt-3 divide-y divide-line border-y border-line">
      {sources.map((s) => (
        <li key={s.id} className="py-3">
          <a className="link" href={s.url}>{s.name}</a>
          <span className="block text-muted">
            {STATE[s.status]}
            {s.retrieved && `, checked ${ago(s.retrieved)}`}. {s.detail}
          </span>
        </li>
      ))}
      <li className="py-3">
        <a className="link" href="https://www.openstreetmap.org/#map=17/40.8075/-73.9626">OpenStreetMap campus paths</a>
        <span className="block text-muted">Mapped by volunteers. Used for step-free paths.</span>
      </li>
      <li className="py-3">
        <a className="link" href="https://visit.columbia.edu/sites/default/files/content/Columbia%20Univ_Morningside_Accessibility%20Map_05-2019.pdf">Columbia’s May 2019 access map</a>
        <span className="block text-muted">Selected statements, copied by hand. They may have changed since.</span>
      </li>
    </ul>
  );
}
